import pandas as pd
import sqlite3
import os
from pyproj import Transformer

# 1. Start Fresh
if os.path.exists("project.db"):
    os.remove("project.db")

# 2. Load Data
hdb_df = pd.read_csv("HDBCarparkInformation.csv")
ev_df = pd.read_csv("Electric_Vehicle_Charging_Points_Jan 2026.csv")

# 3. Fix Postal Codes
ev_df['PostalCode'] = ev_df['PostalCode'].astype(str).str.zfill(6)

# 4. Town Map
town_map = {
    '01': 'Downtown', '02': 'Downtown', '03': 'Downtown', '04': 'Downtown', '05': 'Downtown', '06': 'Downtown',
    '07': 'Tanjong Pagar', '08': 'Tanjong Pagar', '09': 'Telok Blangah', '10': 'Harbourfront',
    '11': 'Pasir Panjang', '12': 'Pasir Panjang', '13': 'Pasir Panjang', '14': 'Queenstown', '15': 'Queenstown', '16': 'Tiong Bahru',
    '17': 'High Street', '18': 'Middle Road', '19': 'Golden Mile', '20': 'Little India', '21': 'Little India',
    '22': 'Orchard', '23': 'Orchard', '24': 'Newton', '25': 'Bukit Timah', '26': 'Bukit Timah', '27': 'Bukit Timah',
    '28': 'Novena', '29': 'Novena', '30': 'Novena', '31': 'Toa Payoh', '32': 'Toa Payoh', '33': 'Toa Payoh',
    '34': 'Macpherson', '35': 'Macpherson', '36': 'Macpherson', '37': 'Macpherson', '38': 'Geylang', '39': 'Geylang',
    '40': 'Eunos', '41': 'Eunos', '42': 'Katong', '43': 'Katong', '44': 'Siglap', '45': 'Siglap', '46': 'Bedok', '47': 'Bedok',
    '48': 'Upper East Coast', '49': 'Loyang', '50': 'Changi', '51': 'Pasir Ris', '52': 'Tampines',
    '53': 'Hougang', '54': 'Sengkang', '55': 'Serangoon', '56': 'Ang Mo Kio', '57': 'Bishan', '58': 'Upper Bukit Timah', '59': 'Upper Bukit Timah',
    '60': 'Jurong East', '61': 'Jurong East', '62': 'Jurong West', '63': 'Jurong West', '64': 'Jurong West',
    '65': 'Bukit Batok', '66': 'Bukit Batok', '67': 'Bukit Panjang', '68': 'Choa Chu Kang', '69': 'Limbang', '70': 'Tengah',
    '71': 'Lim Chu Kang', '72': 'Kranji', '73': 'Woodlands', '75': 'Sembawang', '76': 'Yishun', '77': 'Upper Thomson', '78': 'Upper Thomson',
    '79': 'Seletar', '80': 'Seletar', '81': 'Pulau Ubin', '82': 'Punggol'
}
ev_df['planning_area'] = ev_df['PostalCode'].str[:2].map(town_map).fillna('Other')

# 5. HDB Coordinate Conversion (SVY21 -> WGS84)
transformer = Transformer.from_crs("epsg:3414", "epsg:4326")
def convert_hdb(row):
    lat, lon = transformer.transform(row['y_coord'], row['x_coord'])
    return pd.Series([lat, lon])
hdb_df[['latitude', 'longitude']] = hdb_df.apply(convert_hdb, axis=1)

# 6. Rename columns first so all subsequent steps use clean names
ev_rename = {
    'EV Charger Registration Code': 'id',
    'No. of Charging Outlets':      'outlets',
    'plugType':                      'plug_type',
    'chargingSpeed':                 'charging_speed',
    'PostalCode':                    'postal_code',
    'Floor No':                      'floor_number',
    'Lot No':                        'lot_number',
    'Is the charger publicly accessible?': 'is_public',
    'Block/House No':                'block',
    'Street Name':                   'street_name',
    'Building Name':                 'building_name'
}
hdb_rename = {
    'car_park_no':            'id',
    'car_park_type':          'type',
    'type_of_parking_system': 'parking_type',
    'car_park_decks':         'number_of_decks',
    'car_park_basement':      'basement'
}
ev_df  = ev_df.rename(columns=ev_rename)
hdb_df = hdb_df.rename(columns=hdb_rename)

# 7. Clean building_name: null out generic structure descriptors
generic_names = [
    'MULTI STOREY CAR PARK', 'MULTI-STOREY CAR PARK',
    'SURFACE CAR PARK', 'BASEMENT CAR PARK', 'CAR PARK',
]
ev_df['building_name'] = ev_df['building_name'].apply(
    lambda x: None if pd.isna(x) or str(x).strip().upper() in generic_names else x
)

# 8. Build clean address after building_name is fixed
ev_df['address'] = (
    ev_df['block'].astype(str) + " " +
    ev_df['street_name'] +
    ev_df['building_name'].apply(lambda x: f", {x}" if pd.notna(x) else "") +
    " S(" + ev_df['postal_code'] + ")"
).str.strip()

# 9. Remove duplicate charger IDs
# Two types of duplicates exist in the source data:
#   Type A: Fully identical rows (data entry error) → drop all but first
#   Type B: Same ID, different plug_type/speed (multi-connector unit) → keep all
#
# Strategy: flag rows where ALL columns are identical and drop the extras.
# Rows with same ID but different plug/speed are NOT identical so they survive.
before = len(ev_df)
ev_df = ev_df.drop_duplicates()
after = len(ev_df)
print(f"  Duplicate rows dropped: {before - after}")
print(f"  Charger records remaining: {after}")

# Sanity check: how many IDs still appear more than once (legitimate multi-connector)?
remaining_dupes = ev_df['id'].duplicated(keep=False).sum()
print(f"  Legitimate multi-connector entries (same ID, diff plug): {remaining_dupes}")

# Each row = one connector. Deduplicate to one row per station,
# keeping the first connector row. The outlets column already
# records the total connector count for the station.
before = len(ev_df)
ev_df = ev_df.drop_duplicates(subset=['id'])
print(f"  Deduplicated to one row per station: {before} connectors → {len(ev_df)} stations")

# 10. Save
conn = sqlite3.connect("project.db")
hdb_df.drop(columns=['x_coord', 'y_coord']).to_sql("carparks", conn, index=False)
ev_df.to_sql("chargers", conn, index=False)
conn.close()

print(f"\nSuccess! project.db created.")
print(f"  Chargers saved: {len(ev_df)}")
print(f"  Carparks saved: {len(hdb_df)}")