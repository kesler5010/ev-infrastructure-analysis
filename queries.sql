-- queries.sql
-- Curated analytical queries for the EV Infrastructure project.
-- These queries are the SQL backbone of search.py's analysis modes.
-- Additional ad-hoc queries are included here as a reference/showcase.
-- Run individual queries via DB Browser for SQLite or search.py.

-- ═════════════════════════════════════════════════════════════════
-- SECTION 1: Town Coverage (backs search.py Mode 1)
-- ═════════════════════════════════════════════════════════════════

-- Q1. Full town ranking by outlets per HDB carpark (residential only)
-- Finding: 19 of 39 residential towns fall below the national median
--          of 4.30 outlets/carpark. Limbang is the worst at 0.92.
SELECT
    ch.planning_area,
    COUNT(DISTINCT ct.id)                                AS total_carparks,
    COUNT(DISTINCT ch.id)                                AS total_stations,
    SUM(ch.outlets)                                      AS total_outlets,
    SUM(CASE WHEN ch.charging_speed >= 50 THEN 1 ELSE 0 END) AS fast_chargers,
    ROUND(CAST(SUM(ch.outlets) AS FLOAT) / COUNT(DISTINCT ct.id), 2) AS outlets_per_carpark
FROM chargers ch
JOIN carpark_towns ct ON ch.planning_area = ct.planning_area
GROUP BY ch.planning_area
HAVING COUNT(DISTINCT ct.id) > 0
ORDER BY outlets_per_carpark ASC;

-- Q2. Towns with zero fast chargers (50kW+)
-- Finding: Limbang and Lim Chu Kang have no fast charging at all.
SELECT planning_area, total_stations, total_outlets, fast_charger_count
FROM town_infrastructure_stats
WHERE fast_charger_count = 0
  AND planning_area != 'Other'
ORDER BY total_stations DESC;

-- ═════════════════════════════════════════════════════════════════
-- SECTION 2: Operator Analysis (backs search.py Mode 2 & 5)
-- ═════════════════════════════════════════════════════════════════

-- Q3. National operator market share (Top 10)
-- Finding: Top 5 operators control ~91% of all public chargers.
--          SP Mobility leads with 26% share across 48 towns.
SELECT operator, total_stations, national_share_pct, towns_present, avg_speed_kw
FROM operator_market_share
LIMIT 10;

-- Q4. Operator breakdown for a specific town (example: Sengkang)
-- Finding: SP Mobility holds 54.3% in Sengkang — moderate concentration risk.
SELECT operator, charger_count, outlet_count, avg_speed,
       ROUND(100.0 * charger_count / SUM(charger_count) OVER (), 1) AS share_pct
FROM operator_dominance
WHERE planning_area = 'Sengkang'
ORDER BY charger_count DESC;

-- Q5. Operator concentration risk — top operator share per town
-- Finding: Limbang, Loyang, Pulau Ubin, Lim Chu Kang all have
--          100% single-operator control (SP Mobility).
SELECT
    od.planning_area,
    od.operator AS top_operator,
    ROUND(100.0 * od.charger_count /
        SUM(od.charger_count) OVER (PARTITION BY od.planning_area), 1
    ) AS share_pct
FROM operator_dominance od
WHERE od.planning_area != 'Other'
GROUP BY od.planning_area
HAVING od.charger_count = MAX(od.charger_count)
ORDER BY share_pct DESC;

-- Q6. Which operator has the highest average charging speed?
-- Finding: Smaller operators (Tesla, EV Mobility) trend faster —
--          they compete on speed rather than volume.
SELECT operator, avg_speed_kw, total_stations
FROM operator_market_share
WHERE total_stations >= 10
ORDER BY avg_speed_kw DESC
LIMIT 10;

-- ═════════════════════════════════════════════════════════════════
-- SECTION 3: Speed Tiers (backs search.py Mode 3)
-- ═════════════════════════════════════════════════════════════════

-- Q7. Speed tier breakdown per town (slow / medium / fast)
-- Finding: Most residential towns are dominated by slow (<22kW) chargers.
--          Sengkang and Geylang have the lowest fast charger percentages.
SELECT planning_area, slow_chargers, medium_chargers, fast_chargers,
       total_stations, fast_charger_pct
FROM speed_tier_breakdown
WHERE planning_area != 'Other'
ORDER BY fast_charger_pct ASC;

-- Q8. Fast chargers (50kW+) in underserved towns
-- Finding: Woodlands has 145 carparks but only 21 fast chargers —
--          the worst fast charger density among large residential towns.
SELECT address, operator, charging_speed, outlets
FROM fast_charging_hubs
WHERE planning_area IN (
    'Limbang','Woodlands','Sengkang','Punggol',
    'Bedok','Tampines','Hougang','Ang Mo Kio'
)
ORDER BY planning_area, charging_speed DESC;

-- ═════════════════════════════════════════════════════════════════
-- SECTION 4: Proximity Search (backs search.py Mode 4)
-- ═════════════════════════════════════════════════════════════════

-- Q9. Chargers within ~500m of a given street
-- Note: Use search.py Mode 4 for the interactive version.
WITH target AS (
    SELECT AVG(latitude) AS lat, AVG(longitude) AS lon
    FROM chargers
    WHERE street_name LIKE '%PUNGGOL CENTRAL%'
)
SELECT
    c.address, c.operator,
    COUNT(*)            AS stations,
    SUM(c.outlets)      AS total_outlets,
    MIN(c.charging_speed) AS min_kw,
    MAX(c.charging_speed) AS max_kw,
    ROUND(SQRT(MIN(
        (c.latitude - t.lat)*(c.latitude - t.lat) +
        (c.longitude - t.lon)*(c.longitude - t.lon)
    )) * 111320, 0) AS dist_m
FROM chargers c, target t
WHERE (
    (c.latitude  - t.lat)*(c.latitude  - t.lat) +
    (c.longitude - t.lon)*(c.longitude - t.lon)
) <= 0.0000202
GROUP BY c.address, c.operator
ORDER BY dist_m ASC
LIMIT 20;