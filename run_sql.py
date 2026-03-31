import sqlite3
import pandas as pd
import numpy as np

conn = sqlite3.connect("project.db")

# ─────────────────────────────────────────────────────────────────
# STEP 1: Assign towns to carparks and save as a table.
# Done in Python because SQLite can't do nearest-neighbour lookups
# in correlated subqueries. Saved as "carpark_towns" so views can
# JOIN it to get outlets_per_carpark ratios.
# ─────────────────────────────────────────────────────────────────
print("Assigning towns to carparks...")

carparks_df = pd.read_sql_query(
    "SELECT id, address, latitude, longitude FROM carparks", conn
)
chargers_df = pd.read_sql_query(
    "SELECT planning_area, latitude, longitude FROM chargers", conn
)

street_town_map = {
    'WOODLANDS': 'Woodlands',
    'YISHUN': 'Yishun',
    'SENGKANG': 'Sengkang', 'COMPASSVALE': 'Sengkang', 'RIVERVALE': 'Sengkang',
    'PUNGGOL': 'Punggol',
    'HOUGANG': 'Hougang', 'UPPER SERANGOON': 'Hougang',
    'TAMPINES': 'Tampines',
    'BEDOK': 'Bedok', 'NEW UPPER CHANGI': 'Bedok',
    'ANG MO KIO': 'Ang Mo Kio',
    'TOA PAYOH': 'Toa Payoh',
    'BISHAN': 'Bishan', 'SIN MING': 'Bishan',
    'SERANGOON': 'Serangoon',
    'BUKIT BATOK': 'Bukit Batok',
    'BUKIT PANJANG': 'Bukit Panjang', 'PENDING': 'Bukit Panjang',
    'CHOA CHU KANG': 'Choa Chu Kang', 'TECK WHYE': 'Choa Chu Kang', 'KANG CHING': 'Choa Chu Kang',
    'JURONG WEST': 'Jurong West', 'BOON LAY': 'Jurong West',
    'JURONG EAST': 'Jurong East',
    'QUEENSTOWN': 'Queenstown', 'COMMONWEALTH': 'Queenstown', 'MARGARET': 'Queenstown',
    'TIONG BAHRU': 'Tiong Bahru',
    'GEYLANG': 'Geylang',
    'PASIR RIS': 'Pasir Ris',
    'SEMBAWANG': 'Sembawang', 'CANBERRA': 'Sembawang',
    'MACPHERSON': 'Macpherson', 'PAYA LEBAR': 'Macpherson',
    'EUNOS': 'Eunos',
    'PASIR PANJANG': 'Pasir Panjang',
    'TELOK BLANGAH': 'Telok Blangah',
    'SELETAR': 'Seletar',
    'SIGLAP': 'Siglap',
    'LIMBANG': 'Limbang',
    'LITTLE INDIA': 'Little India', 'RACE COURSE': 'Little India',
    'HARBOURFRONT': 'Harbourfront',
}

def assign_town(address):
    addr_upper = address.upper()
    for keyword, town in street_town_map.items():
        if keyword in addr_upper:
            return town
    return None

carparks_df['planning_area'] = carparks_df['address'].apply(assign_town)

unmatched = carparks_df['planning_area'].isna()
if unmatched.sum() > 0:
    clats  = chargers_df['latitude'].values
    clons  = chargers_df['longitude'].values
    ctowns = chargers_df['planning_area'].values

    def nearest_town(row):
        dlat = clats - row['latitude']
        dlon = clons - row['longitude']
        return ctowns[np.argmin(dlat * dlat + dlon * dlon)]

    carparks_df.loc[unmatched, 'planning_area'] = (
        carparks_df[unmatched].apply(nearest_town, axis=1)
    )

print(f"  Street-matched:  {(~unmatched).sum()} carparks")
print(f"  Fallback needed: {unmatched.sum()} carparks")

carparks_df[['id', 'planning_area']].to_sql(
    "carpark_towns", conn, if_exists="replace", index=False
)
print("  Saved to 'carpark_towns' table.\n")

# ─────────────────────────────────────────────────────────────────
# STEP 2: Drop all views, then recreate them cleanly.
# Each statement is run individually so an error is easy to locate.
# ─────────────────────────────────────────────────────────────────
print("Creating views and indexes...")

statements = [
    # --- Indexes ---
    'CREATE INDEX IF NOT EXISTS "idx_carpark_geo"   ON "carparks" ("latitude", "longitude")',
    'CREATE INDEX IF NOT EXISTS "idx_charger_geo"   ON "chargers" ("latitude", "longitude")',
    'CREATE INDEX IF NOT EXISTS "idx_charger_town"  ON "chargers" ("planning_area")',
    'CREATE INDEX IF NOT EXISTS "idx_charger_speed" ON "chargers" ("charging_speed")',
    'CREATE INDEX IF NOT EXISTS "idx_charger_op"    ON "chargers" ("operator")',

    # --- Drop all known views (active and retired) ---
    'DROP VIEW IF EXISTS "fast_charging_hubs"',
    'DROP VIEW IF EXISTS "operator_dominance"',
    'DROP VIEW IF EXISTS "town_infrastructure_stats"',
    'DROP VIEW IF EXISTS "operator_market_share"',
    'DROP VIEW IF EXISTS "speed_tier_breakdown"',
    'DROP VIEW IF EXISTS "perk_priority_chargers"',
    'DROP VIEW IF EXISTS "underserved_carparks"',
    'DROP VIEW IF EXISTS "charger_priority_scores"',

    # --- VIEW 1: fast_charging_hubs ---
    """CREATE VIEW "fast_charging_hubs" AS
    SELECT "id", "planning_area", "address", "operator", "charging_speed", "outlets"
    FROM "chargers"
    WHERE "charging_speed" >= 50""",

    # --- VIEW 2: operator_dominance ---
    """CREATE VIEW "operator_dominance" AS
    SELECT
        "planning_area",
        "operator",
        COUNT(*)                        AS "charger_count",
        SUM("outlets")                  AS "outlet_count",
        ROUND(AVG("charging_speed"), 1) AS "avg_speed"
    FROM "chargers"
    GROUP BY "planning_area", "operator" """,

    # --- VIEW 3: town_infrastructure_stats ---
    # NOTE: carpark counts use a correlated subquery, NOT a JOIN.
    # A JOIN on planning_area is one-to-many — every charger row
    # matches all carparks in that town, inflating SUM(outlets) by
    # the carpark count. The subquery looks up counts independently.
    """CREATE VIEW "town_infrastructure_stats" AS
    SELECT
        ch.planning_area,
        COUNT(DISTINCT ch.id)            AS "total_stations",
        SUM(ch.outlets)                  AS "total_outlets",
        ROUND(AVG(ch.charging_speed), 1) AS "avg_speed_kw",
        SUM(CASE WHEN ch.charging_speed >= 50 THEN 1 ELSE 0 END) AS "fast_charger_count",
        COUNT(DISTINCT ch.operator)      AS "operator_count",
        (SELECT COUNT(*)
         FROM carpark_towns ct
         WHERE ct.planning_area = ch.planning_area)            AS "total_carparks",
        CASE
            WHEN (SELECT COUNT(*) FROM carpark_towns ct
                  WHERE ct.planning_area = ch.planning_area) > 0
            THEN ROUND(
                CAST(SUM(ch.outlets) AS FLOAT) /
                (SELECT COUNT(*) FROM carpark_towns ct
                 WHERE ct.planning_area = ch.planning_area), 2)
            ELSE NULL
        END AS "outlets_per_carpark"
    FROM "chargers" ch
    GROUP BY ch.planning_area""",

    # --- VIEW 4: operator_market_share ---
    """CREATE VIEW "operator_market_share" AS
    SELECT
        "operator",
        COUNT(*)                        AS "total_stations",
        SUM("outlets")                  AS "total_outlets",
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS "national_share_pct",
        ROUND(AVG("charging_speed"), 1) AS "avg_speed_kw",
        COUNT(DISTINCT "planning_area") AS "towns_present"
    FROM "chargers"
    GROUP BY "operator"
    ORDER BY "total_stations" DESC""",

    # --- VIEW 5: speed_tier_breakdown ---
    """CREATE VIEW "speed_tier_breakdown" AS
    SELECT
        "planning_area",
        SUM(CASE WHEN "charging_speed" < 22  THEN 1 ELSE 0 END) AS "slow_chargers",
        SUM(CASE WHEN "charging_speed" >= 22
                 AND "charging_speed" < 50   THEN 1 ELSE 0 END) AS "medium_chargers",
        SUM(CASE WHEN "charging_speed" >= 50 THEN 1 ELSE 0 END) AS "fast_chargers",
        COUNT(*)                                                  AS "total_stations",
        ROUND(100.0 * SUM(CASE WHEN "charging_speed" >= 50 THEN 1 ELSE 0 END) / COUNT(*), 1)
            AS "fast_charger_pct"
    FROM "chargers"
    GROUP BY "planning_area" """,
]

cursor = conn.cursor()
try:
    for stmt in statements:
        cursor.execute(stmt)
    conn.commit()
    print("All views and indexes created successfully.\n")
except Exception as e:
    print(f"Error: {e}")
    conn.close()
    exit()

# ─────────────────────────────────────────────────────────────────
# STEP 3: Sanity checks
# ─────────────────────────────────────────────────────────────────
checks = [
    ("fast_charging_hubs",        "Fast chargers (50kW+)"),
    ("operator_dominance",        "Operator-town combinations"),
    ("town_infrastructure_stats", "Planning areas with charger data"),
    ("operator_market_share",     "Operators nationally"),
    ("speed_tier_breakdown",      "Towns with speed tier data"),
]

for view, label in checks:
    cursor.execute(f"SELECT COUNT(*) FROM {view}")
    count = cursor.fetchone()[0]
    print(f"  {label:<40} {count}")

cursor.execute("""
    SELECT ROUND(AVG(outlets_per_carpark), 2)
    FROM (
        SELECT outlets_per_carpark
        FROM town_infrastructure_stats
        WHERE total_carparks > 0
        ORDER BY outlets_per_carpark
        LIMIT 2 - (SELECT COUNT(*) FROM town_infrastructure_stats WHERE total_carparks > 0) % 2
        OFFSET (SELECT (COUNT(*) - 1) / 2 FROM town_infrastructure_stats WHERE total_carparks > 0)
    )
""")
median = cursor.fetchone()[0]
print(f"\n  Median outlets/carpark (residential towns): {median}")

conn.close()