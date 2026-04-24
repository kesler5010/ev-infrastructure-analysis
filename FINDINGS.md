# EV Infrastructure Analysis — Findings & Methodology
**Dataset:** LTA Electric Vehicle Charging Points (January 2026) × HDB Carpark Information
**Scope:** Public EV charging infrastructure across residential Singapore planning areas
**Tools:** Python (pandas, numpy, pyproj), SQLite

---

## Data Scope

### What This Dataset Covers
The LTA EV charger dataset contains **public chargers only** (`is_public = Yes` across all records). Charger locations span three distinct venue types:
- **HDB carparks** — identified by NULL or generic building names
- **Private residential developments** — condominiums such as Sunset Way Residence, McNair Spring
- **Commercial properties** — malls (Great World City, Pasir Ris Mall), offices (Guoco Tower), institutions (Temasek Polytechnic)

The HDB Carpark dataset covers **2,263 HDB-managed carparks** with coordinates in SVY21 format, converted to WGS84 (lat/lon) during cleaning.

### Key Data Limitation: No Direct Join Between Datasets
There is no shared key between the EV charger and HDB carpark datasets. Proximity-based joins were tested at thresholds from 10m to 200m but showed no stable plateau in charger assignment — suggesting carpark centroids and charger GPS coordinates are not precise enough for reliable spatial matching at the individual carpark level. Analysis was therefore conducted at the **planning area level**, where charger town assignment via postal code is exact.

### Excluded Planning Areas
The following areas were excluded from the coverage adequacy analysis as they contain **zero HDB carparks**, making the outlets-per-carpark ratio meaningless:

> High Street, Kranji, Lim Chu Kang, Loyang, Newton, Orchard, Pulau Ubin, Upper East Coast, Upper Thomson

These are primarily commercial districts, industrial zones, or low-density areas without public HDB housing.

---

## Data Cleaning Summary

### EV Charger Dataset
| Issue | Finding | Resolution |
|---|---|---|
| Postal codes | Some 5-digit codes (should be 6) | Zero-padded with `.zfill(6)` |
| Building name | 1,763 rows had "MULTI STOREY CAR PARK" as building name | Nulled out — structure type, not a name |
| Row structure | Each row = one **connector**, not one station | Deduplicated to one row per station using `id` |
| Duplicate connectors | 10,876 raw rows → 8,754 unique stations after deduplication | `drop_duplicates(subset=['id'])` applied |

**On the connector structure:** The `evCpId` column (`R119078R-001`, `R119078R-002`) reveals that each physical charger station can have multiple connector rows. The `outlets` column records the total connector count per station and is repeated across all connector rows — summing it at the raw row level would double-count. Deduplication to one row per station ensures `SUM(outlets)` is accurate.

### HDB Carpark Dataset
No missing values. The `type` column contains 7 distinct values including edge cases (`COVERED CAR PARK`, `MECHANISED CAR PARK`) not reflected in the original schema constraints. The `free_parking` column has a third value (`SUN & PH FR 1PM-10.30PM`) beyond the two originally documented. Schema CHECK constraints updated accordingly.

---

## Methodology Note: Why Lift Analysis Was Abandoned

### What We Tried
The initial scoring model assigned arbitrary weights to carpark features (night parking, deck count, free parking etc.) to rank carparks by suitability for EV charger installation. To make this defensible, we attempted a **lift analysis** — a statistical technique that checks whether chargers are disproportionately placed at carparks with certain features.

```
Lift = P(feature | served carparks) / P(feature | all carparks)
```

A lift > 1 means a feature is more prevalent among served carparks than in the general population — i.e., chargers are disproportionately placed where that feature exists — allowing data-derived weights to replace guessed ones.

### What the Data Revealed
The lift analysis returned near-1.0 scores across every feature:

| Feature | Lift | Signal |
|---|---|---|
| Night Parking | 1.002 | ~ Neutral |
| Free Parking | 1.009 | ~ Neutral |
| Multi-Storey Type | 0.998 | ~ Neutral |
| Electronic Parking | 1.004 | ~ Neutral |
| Deck Count (correlation r) | 0.003 | ~ Neutral |

### Why This Happened
**98.1% of HDB carparks already have at least one EV charger within 200m.** With almost no contrast between served and unserved carparks, every lift score collapses to ~1.0. There is no statistical signal extractable from a binary served/unserved label when 98% of the dataset falls on one side — the problem is statistically degenerate.

### What We Changed
The binary framing was abandoned in favour of a **coverage adequacy ratio**:

```
outlets_per_carpark = total EV outlets in town / total HDB carparks in town
```

This reframes the question from *"does this carpark have a charger?"* to *"is this town's charging capacity proportionate to its carpark density?"* — a more nuanced and actionable question for infrastructure planning.

Recognising that the original problem framing was statistically degenerate — rather than proceeding with meaningless weights — is a core part of responsible data analysis.

---

## Key Findings

### Finding 1: Singapore's EV Rollout Is Broad But Uneven in Depth
After deduplication, Singapore has **8,754 registered public charging stations** across 49 planning areas. Coverage is near-universal at the binary level (98.1% of HDB carparks have a charger within 200m), but the **outlets-per-carpark ratio reveals stark geographic inequality** at the town level.

The national median is **4.30 outlets per HDB carpark**. Towns range from 0.92 (Limbang) to 47.83 (Downtown) — a 52× gap.

### Finding 2: 19 of 39 Residential Towns Are Below the National Median

| Town | Carparks | Outlets | Outlets/CP | Fast (50kW+) |
|---|---|---|---|---|
| Limbang | 13 | 12 | 0.92 | 0 |
| Queenstown | 106 | 324 | 3.06 | 14 |
| Macpherson | 51 | 161 | 3.16 | 13 |
| Golden Mile | 9 | 29 | 3.22 | 3 |
| Pasir Ris | 65 | 214 | 3.29 | 17 |
| Woodlands | 145 | 502 | 3.46 | 21 |
| Sengkang | 102 | 358 | 3.51 | 10 |
| Punggol | 102 | 360 | 3.53 | 18 |
| Little India | 28 | 104 | 3.71 | 11 |
| Serangoon | 48 | 179 | 3.73 | 3 |
| Ang Mo Kio | 102 | 383 | 3.75 | 21 |
| Geylang | 51 | 165 | 3.78 | 3 |
| Siglap | 21 | 81 | 3.86 | 3 |
| Bedok | 107 | 413 | 3.86 | 7 |
| Sembawang | 61 | 240 | 3.93 | 21 |
| Bishan | 51 | 204 | 4.00 | 23 |
| Tampines | 157 | 645 | 4.11 | 26 |
| Tiong Bahru | 49 | 203 | 4.14 | 5 |
| Hougang | 105 | 442 | 4.21 | 17 |

These 19 towns contain **1,373 HDB carparks** and only **5,047 EV outlets** — averaging 3.67 outlets/carpark against the national median of 4.30.

### Finding 3: Limbang Is the Most Underserved Residential Town
Limbang stands out as a clear outlier — 13 HDB carparks served by only 12 EV outlets (0.92 outlets/carpark) and **zero fast chargers (≥50kW)**. SP Mobility controls 100% of Limbang's chargers, compounding the supply resilience risk.

### Finding 4: Fast Charging Is Heavily Concentrated in Commercial Corridors
The highest outlets/carpark towns — Downtown (47.83), Novena (23.00), Middle Road (19.00) — are commercial zones, not residential. High-density residential towns like Woodlands (145 carparks, 21 fast chargers) and Tampines (157 carparks, 26 fast chargers) have comparatively sparse fast charging relative to their population size.

### Finding 5: Large New Towns Are Underserved Despite High Carpark Counts
Woodlands (145 carparks), Tampines (157), Bedok (107), and Hougang (105) all rank in the bottom half of the coverage table despite being among Singapore's largest HDB towns. Infrastructure rollout has not kept pace with carpark density in these mature estates.

### Finding 6: Operator Concentration Risk in Several Towns
4 towns — Limbang, Loyang, Pulau Ubin, Lim Chu Kang — have a single operator controlling 100% of local chargers. A further 7 towns have one operator holding 50–69% share. If a dominant operator underinvests or exits, entire towns face supply disruption with no competitive fallback.

| Risk Level | Towns | Description |
|---|---|---|
| ⚠ High (≥70%) | 4 | Single operator monopoly |
| ~ Moderate (50–69%) | 7 | Weak competition |
| ✓ Competitive (<50%) | 37 | Multiple active operators |

*Note: concentration analysis covers all 48 planning areas with chargers (39 residential + 9 non-residential), hence 4 + 7 + 37 = 48, not 39.*

---

## Recommendations

1. **Prioritise Limbang immediately** — 0.92 outlets/carpark, zero fast chargers, single operator. The most acute gap in the dataset.

2. **Target large underserved towns for fast charger expansion** — Woodlands, Tampines, Bedok, and Hougang combine high carpark counts with below-median coverage and few fast chargers. Investment here reaches the most residents per dollar.

3. **Investigate Sengkang and Punggol** — both are high-density new towns with 102 carparks each, yet below the median at 3.51 and 3.53 outlets/carpark respectively. As EV adoption rises in newer estates, demand will intensify quickly.

4. **Address operator concentration in single-operator towns** — LTA should consider mandating minimum operator diversity in towns where one operator holds >70% share, to protect supply resilience as EV adoption grows.