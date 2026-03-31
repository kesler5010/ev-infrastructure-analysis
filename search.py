import sqlite3
import pandas as pd
import numpy as np
import math
from difflib import get_close_matches

conn = sqlite3.connect("project.db")

# ─────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────
def metres(dist_sq):
    return round(math.sqrt(dist_sq) * 111320, 0)

def get_all_towns():
    """Returns the full list of planning areas in the DB."""
    df = pd.read_sql_query("SELECT DISTINCT planning_area FROM chargers WHERE planning_area != 'Other' ORDER BY planning_area", conn)
    return df['planning_area'].tolist()

def fuzzy_town(user_input, towns):
    """
    Returns the best matching town name for a user input.
    Uses difflib for fuzzy matching — handles common typos like
    'Pungol' → 'Punggol', 'Sengkang' → 'Sengkang'.
    Returns None if no close match found.
    """
    matches = get_close_matches(user_input.strip(), towns, n=1, cutoff=0.6)
    if matches:
        matched = matches[0]
        if matched.lower() != user_input.strip().lower():
            print(f"  (Matched '{user_input}' → '{matched}')")
        return matched
    print(f"  No planning area found matching '{user_input}'.")
    print(f"  Available areas: {', '.join(towns)}")
    return None

# ─────────────────────────────────────────────────────────────────
# MODE 1: Town coverage summary
# ─────────────────────────────────────────────────────────────────
def town_coverage():
    charger_stats = pd.read_sql_query("""
        SELECT
            planning_area,
            COUNT(DISTINCT id)   AS total_stations,
            SUM(outlets)         AS total_outlets,
            SUM(CASE WHEN charging_speed >= 50 THEN 1 ELSE 0 END) AS fast_chargers
        FROM chargers
        GROUP BY planning_area
    """, conn)

    carpark_counts = pd.read_sql_query("""
        SELECT planning_area, COUNT(*) AS total_carparks
        FROM carpark_towns
        GROUP BY planning_area
    """, conn)

    df = pd.merge(charger_stats, carpark_counts, on='planning_area', how='left')
    df['total_carparks'] = df['total_carparks'].fillna(0).astype(int)
    df['outlets_per_carpark'] = (
        df['total_outlets'] / df['total_carparks'].replace(0, np.nan)
    ).round(2)

    df = df[df['total_carparks'] > 0].copy()
    df = df.sort_values('outlets_per_carpark')

    median = df['outlets_per_carpark'].median()
    df['status'] = df['outlets_per_carpark'].apply(
        lambda x: '⚠ Underserved' if x < median else '✓ Adequate'
    )
    underserved_count = (df['status'] == '⚠ Underserved').sum()

    print(f"\n--- Town Coverage: Outlets per HDB Carpark ---")
    print(f"    Scope: residential towns with HDB carparks only")
    print(f"    National median: {median:.2f} outlets/carpark")
    print(f"    Underserved towns: {underserved_count} of {len(df)}\n")
    print(f"{'Town':<25} {'Carparks':>9} {'Stations':>9} {'Outlets':>8} {'Fast(50kW+)':>12} {'Outlets/CP':>11} {'Status':>14}")
    print("─" * 93)
    for _, row in df.iterrows():
        print(
            f"{row['planning_area']:<25} "
            f"{int(row['total_carparks']):>9} "
            f"{int(row['total_stations']):>9} "
            f"{int(row['total_outlets']):>8} "
            f"{int(row['fast_chargers']):>12} "
            f"{row['outlets_per_carpark']:>11.2f} "
            f"{row['status']:>14}"
        )

# ─────────────────────────────────────────────────────────────────
# MODE 2: Operator analysis
# ─────────────────────────────────────────────────────────────────
def operator_analysis():
    df = pd.read_sql_query("""
        SELECT operator, total_stations, national_share_pct,
               towns_present, avg_speed_kw
        FROM operator_market_share
        LIMIT 15
    """, conn)
    print("\n--- Top 15 Operators (National) ---")
    print(df.to_string(index=False))

    towns = get_all_towns()
    user_input = input("\nEnter a town to check operator breakdown (e.g. Punggol): ").strip()
    town = fuzzy_town(user_input, towns)
    if not town:
        return

    df2 = pd.read_sql_query(f"""
        SELECT operator, charger_count, outlet_count, avg_speed
        FROM operator_dominance
        WHERE planning_area = '{town}'
        ORDER BY charger_count DESC
    """, conn)

    total = df2['charger_count'].sum()
    df2['share_pct'] = (df2['charger_count'] / total * 100).round(1)
    print(f"\n--- Operator Breakdown: {town} ---")
    print(df2.to_string(index=False))
    top_share = df2['share_pct'].iloc[0]
    if top_share >= 70:
        print(f"\n⚠  Monopoly risk: {df2['operator'].iloc[0]} holds {top_share}% of chargers in {town}.")
    elif top_share >= 50:
        print(f"\n~  Moderate concentration: {df2['operator'].iloc[0]} holds {top_share}% in {town}.")

# ─────────────────────────────────────────────────────────────────
# MODE 3: Speed tier breakdown
# ─────────────────────────────────────────────────────────────────
def speed_tiers():
    df = pd.read_sql_query("""
        SELECT planning_area, slow_chargers, medium_chargers,
               fast_chargers, total_stations, fast_charger_pct
        FROM speed_tier_breakdown
        WHERE planning_area != 'Other'
        ORDER BY fast_charger_pct ASC
    """, conn)
    print("\n--- Speed Tier Breakdown by Town ---")
    print("    Slow: <22kW  |  Medium: 22–49kW  |  Fast: 50kW+")
    print(f"    Sorted by fast charger % ascending (worst first)\n")
    print(df.to_string(index=False))

# ─────────────────────────────────────────────────────────────────
# MODE 4: Proximity search by street
# ─────────────────────────────────────────────────────────────────
def proximity_search():
    street = input("Enter a street name (e.g. PUNGGOL CENTRAL): ").strip().upper()
    df = pd.read_sql_query(f"""
        WITH target AS (
            SELECT AVG(latitude) AS lat, AVG(longitude) AS lon
            FROM chargers
            WHERE street_name LIKE '%{street}%'
        ),
        nearby AS (
            SELECT
                c.address, c.operator, c.charging_speed, c.outlets,
                ((c.latitude  - t.lat) * (c.latitude  - t.lat) +
                 (c.longitude - t.lon) * (c.longitude - t.lon)) AS dist_sq
            FROM chargers c, target t
            WHERE dist_sq <= 0.0000202
        )
        SELECT
            address, operator,
            COUNT(*)              AS stations,
            SUM(outlets)          AS total_outlets,
            MIN(charging_speed)   AS min_kw,
            MAX(charging_speed)   AS max_kw,
            ROUND(SQRT(MIN(dist_sq)) * 111320, 0) AS dist_m
        FROM nearby
        GROUP BY address, operator
        ORDER BY dist_m ASC
        LIMIT 30
    """, conn)

    if df.empty:
        print(f"\n  No chargers found within 500m of '{street}'.")
        print(f"  This street may have no registered public EV chargers (as of Jan 2026).")
    else:
        print(f"\n--- {len(df)} locations within ~500m of '{street}' ---")
        print(df.to_string(index=False))

# ─────────────────────────────────────────────────────────────────
# MODE 5: Operator concentration risk
# ─────────────────────────────────────────────────────────────────
def operator_concentration():
    df = pd.read_sql_query("""
        SELECT
            od.planning_area, od.operator, od.charger_count,
            ROUND(100.0 * od.charger_count /
                SUM(od.charger_count) OVER (PARTITION BY od.planning_area), 1
            ) AS share_pct,
            tis.total_stations
        FROM operator_dominance od
        JOIN town_infrastructure_stats tis
          ON od.planning_area = tis.planning_area
        WHERE od.planning_area != 'Other'
    """, conn)

    top = (
        df.sort_values('share_pct', ascending=False)
        .drop_duplicates(subset='planning_area')
        .sort_values('share_pct', ascending=False)
        .reset_index(drop=True)
    )

    def risk(pct):
        if pct >= 70: return '⚠ High risk'
        if pct >= 50: return '~ Moderate'
        return '✓ Competitive'

    top['risk'] = top['share_pct'].apply(risk)

    high_risk   = top[top['share_pct'] >= 70]
    moderate    = top[(top['share_pct'] >= 50) & (top['share_pct'] < 70)]
    competitive = top[top['share_pct'] < 50]

    print(f"\n--- Operator Concentration Risk ---")
    print(f"    High risk (≥70%):   {len(high_risk)} towns")
    print(f"    Moderate (50–69%):  {len(moderate)} towns")
    print(f"    Competitive (<50%): {len(competitive)} towns\n")
    print(f"{'Town':<25} {'Top Operator':<42} {'Share':>7} {'Stations':>9} {'Risk':>13}")
    print("─" * 99)
    for _, row in top.iterrows():
        print(
            f"{row['planning_area']:<25} "
            f"{row['operator']:<42} "
            f"{row['share_pct']:>6.1f}% "
            f"{int(row['total_stations']):>9} "
            f"{row['risk']:>13}"
        )

# ─────────────────────────────────────────────────────────────────
# MENU — while True loop so user doesn't need to restart
# ─────────────────────────────────────────────────────────────────
MENU = """
╔══════════════════════════════════════╗
║     EV Infrastructure Analyser       ║
╠══════════════════════════════════════╣
║  1. Town coverage (outlets/carpark)  ║
║  2. Operator analysis by town        ║
║  3. Speed tier breakdown             ║
║  4. Proximity search by street       ║
║  5. Operator concentration risk      ║
║  q. Quit                             ║
╚══════════════════════════════════════╝"""

DISPATCH = {
    '1': town_coverage,
    '2': operator_analysis,
    '3': speed_tiers,
    '4': proximity_search,
    '5': operator_concentration,
}

def main():
    print(MENU)
    while True:
        choice = input("\nChoose an option (or 'q' to quit): ").strip().lower()
        if choice == 'q':
            print("Exiting.")
            break
        elif choice in DISPATCH:
            DISPATCH[choice]()
            input("\n[Press Enter to return to menu]")
            print(MENU)
        else:
            print("  Invalid choice. Enter 1–5 or q.")

if __name__ == "__main__":
    main()
    conn.close()