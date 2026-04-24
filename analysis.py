"""
analysis.py
-----------
Produces the town-level EV coverage adequacy report.

Assigns each HDB carpark to a planning area via street keyword matching,
with a nearest-charger fallback for unmatched rows. Excludes towns with
zero HDB carparks (commercial zones) where the outlets-per-carpark ratio
is not meaningful. Outputs a ranked table of all residential towns with
coverage status relative to the national median.
"""

import sqlite3
import pandas as pd
import numpy as np
import re

conn = sqlite3.connect("project.db")

print("Loading tables...")
carparks_df = pd.read_sql_query(
    "SELECT id, address, type, number_of_decks, night_parking, free_parking, parking_type, latitude, longitude FROM carparks",
    conn
)
chargers_df = pd.read_sql_query(
    "SELECT id, planning_area, outlets, charging_speed FROM chargers",
    conn
)
conn.close()

print(f"  Carparks loaded: {len(carparks_df)}")
print(f"  Chargers loaded: {len(chargers_df)}")

# ── 1. Assign towns to carparks via street keyword matching ──────────────────
# HDB addresses follow "BLK XXX STREET NAME" — the street name reliably
# indicates the town. We match known street keywords to planning areas.
# Unmatched carparks fall back to nearest-charger assignment (see below).

street_town_map = {
    # Woodlands
    'WOODLANDS':        'Woodlands',
    # Yishun
    'YISHUN':           'Yishun',
    # Sengkang
    'SENGKANG':         'Sengkang', 'COMPASSVALE': 'Sengkang', 'RIVERVALE': 'Sengkang',
    # Punggol
    'PUNGGOL':          'Punggol',
    # Hougang
    'HOUGANG':          'Hougang', 'UPPER SERANGOON': 'Hougang',
    # Tampines
    'TAMPINES':         'Tampines',
    # Bedok
    'BEDOK':            'Bedok', 'NEW UPPER CHANGI': 'Bedok',
    # Ang Mo Kio
    'ANG MO KIO':       'Ang Mo Kio',
    # Toa Payoh
    'TOA PAYOH':        'Toa Payoh', 'LOR':           'Toa Payoh',
    # Bishan
    'BISHAN':           'Bishan', 'SIN MING':       'Bishan',
    # Serangoon
    'SERANGOON':        'Serangoon',
    # Bukit Batok
    'BUKIT BATOK':      'Bukit Batok',
    # Bukit Panjang
    'BUKIT PANJANG':    'Bukit Panjang', 'PENDING':    'Bukit Panjang',
    # Choa Chu Kang
    'CHOA CHU KANG':    'Choa Chu Kang', 'TECK WHYE':  'Choa Chu Kang', 'KANG CHING': 'Choa Chu Kang',
    # Jurong West
    'JURONG WEST':      'Jurong West', 'BOON LAY':    'Jurong West', 'JURONG WEST': 'Jurong West',
    # Jurong East
    'JURONG EAST':      'Jurong East',
    # Queenstown
    'QUEENSTOWN':       'Queenstown', 'COMMONWEALTH':  'Queenstown', 'MARGARET':    'Queenstown',
    # Tiong Bahru
    'TIONG BAHRU':      'Tiong Bahru',
    # Geylang
    'GEYLANG':          'Geylang',
    # Pasir Ris
    'PASIR RIS':        'Pasir Ris',
    # Sembawang
    'SEMBAWANG':        'Sembawang', 'CANBERRA':     'Sembawang',
    # Macpherson
    'MACPHERSON':       'Macpherson', 'PAYA LEBAR':   'Macpherson',
    # Eunos / Katong
    'EUNOS':            'Eunos',
    # Pasir Panjang
    'PASIR PANJANG':    'Pasir Panjang',
    # Telok Blangah
    'TELOK BLANGAH':    'Telok Blangah',
    # Seletar
    'SELETAR':          'Seletar',
    # Siglap
    'SIGLAP':           'Siglap',
    # Limbang
    'LIMBANG':          'Limbang',
    # Little India
    'LITTLE INDIA':     'Little India', 'RACE COURSE':  'Little India',
    # Harbourfront
    'HARBOURFRONT':     'Harbourfront', 'TELOK BLANGAH': 'Telok Blangah',
}

def assign_town(address):
    addr_upper = address.upper()
    for keyword, town in street_town_map.items():
        if keyword in addr_upper:
            return town
    return None  # Will fall back to nearest charger

carparks_df['planning_area'] = carparks_df['address'].apply(assign_town)

# ── 2. Fall back to nearest charger for unmatched rows ──────────────────────
# Load charger coords for fallback
conn2 = sqlite3.connect("project.db")
charger_coords = pd.read_sql_query(
    "SELECT planning_area, latitude, longitude FROM chargers", conn2
)
conn2.close()

unmatched = carparks_df['planning_area'].isna()
print(f"\n  Street-matched:  {(~unmatched).sum()} carparks")
print(f"  Fallback needed: {unmatched.sum()} carparks")

if unmatched.sum() > 0:
    clats = charger_coords['latitude'].values
    clons = charger_coords['longitude'].values
    ctowns = charger_coords['planning_area'].values

    def nearest_town(row):
        dlat = clats - row['latitude']
        dlon = clons - row['longitude']
        return ctowns[np.argmin(dlat*dlat + dlon*dlon)]

    carparks_df.loc[unmatched, 'planning_area'] = (
        carparks_df[unmatched].apply(nearest_town, axis=1)
    )

# ── 3. Count carparks per town ───────────────────────────────────────────────
carparks_per_town = (
    carparks_df.groupby('planning_area')
    .agg(total_carparks=('id', 'count'))
    .reset_index()
)

# ── 4. Charger stats per town ────────────────────────────────────────────────
charger_stats = (
    chargers_df.groupby('planning_area')
    .agg(
        total_outlets=('outlets', 'sum'),
        total_stations=('id', 'count'),
        avg_speed=('charging_speed', 'mean'),
        fast_chargers=('charging_speed', lambda x: (x >= 50).sum())
    )
    .reset_index()
)

# ── 5. Merge and calculate ratio ─────────────────────────────────────────────
town_df = pd.merge(charger_stats, carparks_per_town, on='planning_area', how='left')
town_df['total_carparks'] = town_df['total_carparks'].fillna(0).astype(int)
town_df['outlets_per_carpark'] = (
    town_df['total_outlets'] / town_df['total_carparks'].replace(0, 1)
).round(2)

# ── 6. EXCLUDE towns with 0 HDB carparks ─────────────────────────────────────
# These are commercial/non-residential zones (Orchard, Downtown, Newton etc.)
# The outlets_per_carpark ratio is meaningless without actual HDB carparks.
no_carpark_towns = town_df[town_df['total_carparks'] == 0]['planning_area'].tolist()
print(f"\n  Excluded (0 HDB carparks): {', '.join(no_carpark_towns)}")

town_df = town_df[town_df['total_carparks'] > 0].copy()

# ── 7. Summary stats ─────────────────────────────────────────────────────────
median_ratio = town_df['outlets_per_carpark'].median()
print(f"\n── Coverage Ratio Stats (residential towns only) ───────────────────")
print(town_df['outlets_per_carpark'].describe().round(2).to_string())
print(f"\nMedian outlets per carpark: {median_ratio:.2f}")
print(f"Residential towns analysed: {len(town_df)}")

# ── 8. Full town ranking ─────────────────────────────────────────────────────
town_df_sorted = town_df.sort_values('outlets_per_carpark')

print("\n── Full Town Ranking: EV Coverage Adequacy (Residential Only) ──────")
print(f"{'Town':<25} {'Carparks':>9} {'Stations':>9} {'Outlets':>8} {'Fast(50kW+)':>12} {'Outlets/CP':>11} {'Status':>14}")
print("─" * 93)

for _, row in town_df_sorted.iterrows():
    status = "⚠ Underserved" if row['outlets_per_carpark'] < median_ratio else "✓ Adequate"
    print(
        f"{row['planning_area']:<25} "
        f"{int(row['total_carparks']):>9} "
        f"{int(row['total_stations']):>9} "
        f"{int(row['total_outlets']):>8} "
        f"{int(row['fast_chargers']):>12} "
        f"{row['outlets_per_carpark']:>11.2f} "
        f"{status:>14}"
    )

# ── 9. Underserved summary ────────────────────────────────────────────────────
underserved = town_df_sorted[town_df_sorted['outlets_per_carpark'] < median_ratio]
print(f"\n── Underserved Towns (below median of {median_ratio:.2f} outlets/carpark) ────")
print(f"Count:                      {len(underserved)} of {len(town_df)} residential towns")
print(f"Total carparks in these:    {underserved['total_carparks'].sum()}")
print(f"Total EV outlets in these:  {underserved['total_outlets'].sum()}")
print(f"Fast chargers (50kW+):      {underserved['fast_chargers'].sum()}")