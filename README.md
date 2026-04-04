# EV Infrastructure Gap Analysis — Singapore (Jan 2026)

**Problem:** Singapore's EV adoption is accelerating, but is charging infrastructure keeping pace with residential demand? This project identifies which towns and carparks are underserved and where investment is most needed.

**Data Sources:**
- [LTA EV Charging Points](https://datamall.lta.gov.sg/) — 8,754 public charging stations (deduplicated from 10,876 raw connector records)
- [HDB Carpark Information](https://data.gov.sg/) — 2,263 HDB-managed carparks across Singapore

**Tools:** Python (pandas, numpy, pyproj), SQLite

---

## Key Findings

- **19 of 39 residential towns** fall below the national median of **4.30 outlets per HDB carpark**
- **Limbang** is the most underserved town: 0.92 outlets/carpark, zero fast chargers (≥50kW)
- **Woodlands, Tampines, Bedok, Hougang** — Singapore's largest HDB towns — all sit below the median despite having 100+ carparks each
- **SP Mobility and ComfortDelGro Engie** together control ~47% of all public chargers nationally
- **Limbang, Loyang, Pulau Ubin, Lim Chu Kang** each have a single operator controlling 100% of local chargers — a supply resilience risk

See [FINDINGS.md](FINDINGS.md) for the full analysis and methodology.

**[View the full visual report →](Analysis Report.pdf)**

---

## Project Structure

```
clean.py            — Loads CSVs, cleans data, builds project.db
run_sql.py          — Creates all views, indexes, and the carpark_towns table
analysis.py         — Town-level coverage analysis (analytical output)
search.py           — Interactive 5-mode query tool
schema.sql          — Database blueprint (documentation)
queries.sql         — Curated SQL queries with findings annotated
FINDINGS.md         — Full methodology, data cleaning notes, and findings
```

---

## How to Run

**1. Install dependencies**
```bash
pip install pandas numpy pyproj
```

**2. Build the database**
```bash
python clean.py
```

**3. Apply views and indexes**
```bash
python run_sql.py
```

**4. Run the interactive analyser**
```bash
python search.py
```

**5. (Optional) View the full town coverage report**
```bash
python analysis.py
```

> `project.db` is a generated file — it is not included in this repo.
> Re-create it by running `clean.py` followed by `run_sql.py`.

---

## Interactive Analyser Modes

| Mode | Description |
|------|-------------|
| 1 | Town coverage ranked by outlets per HDB carpark |
| 2 | Operator market share nationally and by town |
| 3 | Speed tier breakdown (slow / medium / fast) per town |
| 4 | Proximity search — find chargers within 500m of a street |
| 5 | Operator concentration risk by town |

---

## Data Notes

- The raw LTA dataset contains one row per **connector**, not per station. Deduplication to one row per station (8,754) was required before analysis — summing outlets at the raw level would double-count multi-connector units.
- HDB carpark coordinates are in SVY21 format and were converted to WGS84 (lat/lon) using `pyproj`.
- There is no shared key between the two datasets. Town-level joins use postal code sector mapping for chargers and street keyword matching for carparks.
- Analysis is scoped to residential planning areas with HDB carparks. Commercial zones (Orchard, Downtown, Newton etc.) are excluded from the coverage adequacy metric.