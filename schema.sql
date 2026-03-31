-- schema.sql
-- ─────────────────────────────────────────────────────────────────
-- Database blueprint for the EV Infrastructure project.
--
-- IMPORTANT: Tables are created by clean.py (pandas to_sql).
--            Views and indexes are created by run_sql.py.
--            This file is documentation — it is never executed directly.
--
-- Run order:
--   1. python clean.py       → creates carparks + chargers tables
--   2. python run_sql.py     → creates carpark_towns table + all views/indexes
-- ─────────────────────────────────────────────────────────────────

-- ─────────────────────────────────────────────────────────────────
-- TABLE 1: carparks
-- Source: HDB Carpark Information dataset (2,263 carparks)
-- Coordinates converted from SVY21 to WGS84 in clean.py
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE "carparks" (
    "id"                 TEXT PRIMARY KEY,
    "address"            TEXT NOT NULL,
    "latitude"           REAL NOT NULL,
    "longitude"          REAL NOT NULL,
    "type"               TEXT CHECK("type" IN (
                             'BASEMENT CAR PARK',
                             'MULTI-STOREY CAR PARK',
                             'SURFACE CAR PARK',
                             'SURFACE/MULTI-STOREY CAR PARK',
                             'COVERED CAR PARK',
                             'MECHANISED AND SURFACE CAR PARK',
                             'MECHANISED CAR PARK'
                         )),
    "parking_type"       TEXT CHECK("parking_type" IN ('ELECTRONIC PARKING', 'COUPON PARKING')),
    "number_of_decks"    INTEGER DEFAULT 0,
    "basement"           TEXT CHECK("basement" IN ('Y', 'N')),
    "free_parking"       TEXT CHECK("free_parking" IN (
                             'NO',
                             'SUN & PH FR 7AM-10.30PM',
                             'SUN & PH FR 1PM-10.30PM'
                         )),
    "night_parking"      TEXT CHECK("night_parking" IN ('YES', 'NO')),
    "gantry_height"      REAL DEFAULT 0.0,
    "short_term_parking" TEXT
);

-- ─────────────────────────────────────────────────────────────────
-- TABLE 2: chargers
-- Source: LTA EV Charging Points (January 2026)
-- Raw data: 10,876 connector rows → deduplicated to 8,754 stations.
-- Each row = one charging station. All records are publicly accessible.
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE "chargers" (
    "id"             TEXT PRIMARY KEY,
    "planning_area"  TEXT NOT NULL,
    "address"        TEXT NOT NULL,
    "block"          TEXT,
    "street_name"    TEXT,
    "building_name"  TEXT,
    "postal_code"    TEXT NOT NULL,
    "outlets"        INTEGER DEFAULT 1,
    "plug_type"      TEXT,
    "charging_speed" REAL DEFAULT 0.0,
    "floor_number"   TEXT,
    "lot_number"     TEXT,
    "is_public"      TEXT CHECK("is_public" IN ('Yes', 'No')),
    "operator"       TEXT,
    "latitude"       REAL NOT NULL,
    "longitude"      REAL NOT NULL
);

-- ─────────────────────────────────────────────────────────────────
-- TABLE 3: carpark_towns
-- Derived table created by run_sql.py (not from a CSV).
-- Maps each HDB carpark to its planning area via street keyword
-- matching, with nearest-charger fallback for unmatched rows.
-- Used by town_infrastructure_stats view for outlets/carpark ratio.
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE "carpark_towns" (
    "id"            TEXT PRIMARY KEY,
    "planning_area" TEXT NOT NULL
);

-- ─────────────────────────────────────────────────────────────────
-- INDEXES
-- ─────────────────────────────────────────────────────────────────
CREATE INDEX "idx_carpark_geo"   ON "carparks"  ("latitude", "longitude");
CREATE INDEX "idx_charger_geo"   ON "chargers"  ("latitude", "longitude");
CREATE INDEX "idx_charger_town"  ON "chargers"  ("planning_area");
CREATE INDEX "idx_charger_speed" ON "chargers"  ("charging_speed");
CREATE INDEX "idx_charger_op"    ON "chargers"  ("operator");

-- ─────────────────────────────────────────────────────────────────
-- VIEW 1: fast_charging_hubs
-- Chargers at 50kW or above.
-- Used by: queries.sql Q9, search.py Mode 3 (indirectly)
-- ─────────────────────────────────────────────────────────────────
CREATE VIEW "fast_charging_hubs" AS
SELECT "id", "planning_area", "address", "operator", "charging_speed", "outlets"
FROM "chargers"
WHERE "charging_speed" >= 50;

-- ─────────────────────────────────────────────────────────────────
-- VIEW 2: operator_dominance
-- Charger count, outlet count, and avg speed per operator per town.
-- Used by: search.py Mode 2 (operator breakdown), Mode 5 (concentration)
-- ─────────────────────────────────────────────────────────────────
CREATE VIEW "operator_dominance" AS
SELECT
    "planning_area",
    "operator",
    COUNT(*)                        AS "charger_count",
    SUM("outlets")                  AS "outlet_count",
    ROUND(AVG("charging_speed"), 1) AS "avg_speed"
FROM "chargers"
GROUP BY "planning_area", "operator";

-- ─────────────────────────────────────────────────────────────────
-- VIEW 3: town_infrastructure_stats
-- Aggregate EV supply metrics per planning area.
-- Joins carpark_towns to include total_carparks and outlets_per_carpark.
-- Used by: search.py Mode 1, Mode 5, queries.sql Q1–Q3
-- ─────────────────────────────────────────────────────────────────
-- NOTE: carpark counts use a correlated subquery, NOT a JOIN.
-- A JOIN on planning_area is one-to-many — every charger row matches
-- all carparks in that town, inflating SUM(outlets) by the carpark
-- count. The subquery looks up counts independently per town.
CREATE VIEW "town_infrastructure_stats" AS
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
GROUP BY ch.planning_area;

-- ─────────────────────────────────────────────────────────────────
-- VIEW 4: operator_market_share
-- Each operator's national share of chargers.
-- Used by: search.py Mode 2, queries.sql Q4, Q7
-- ─────────────────────────────────────────────────────────────────
CREATE VIEW "operator_market_share" AS
SELECT
    "operator",
    COUNT(*)                        AS "total_stations",
    SUM("outlets")                  AS "total_outlets",
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS "national_share_pct",
    ROUND(AVG("charging_speed"), 1) AS "avg_speed_kw",
    COUNT(DISTINCT "planning_area") AS "towns_present"
FROM "chargers"
GROUP BY "operator"
ORDER BY "total_stations" DESC;

-- ─────────────────────────────────────────────────────────────────
-- VIEW 5: speed_tier_breakdown
-- Slow (<22kW) / Medium (22–49kW) / Fast (50kW+) split per town.
-- Used by: search.py Mode 3, queries.sql Q8
-- ─────────────────────────────────────────────────────────────────
CREATE VIEW "speed_tier_breakdown" AS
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
GROUP BY "planning_area";

-- ─────────────────────────────────────────────────────────────────
-- RETIRED VIEWS (kept here for reference, removed from DB)
-- These were dropped because the underlying approach was changed.
--
-- perk_priority_chargers  — proximity join proved unreliable at
--                           carpark level (no stable threshold found)
-- underserved_carparks    — binary served/unserved framing abandoned
--                           after lift analysis showed 98.1% coverage
-- charger_priority_scores — arbitrary scoring weights replaced by
--                           data-driven outlets_per_carpark ratio
-- ─────────────────────────────────────────────────────────────────