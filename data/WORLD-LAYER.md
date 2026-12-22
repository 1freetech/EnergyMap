# World atlas layer — provenance (December 21, 2026 refresh)

## Files

| File | Records | Content |
|---|---:|---|
| `world-1gw-01.json` | 83 | Asia-Pacific ≥1 GW power plants |
| `world-1gw-02.json` | 83 | Europe & Central Asia ≥1 GW power plants (incl. Russia, Turkey) |
| `world-1gw-03.json` | 52 | Americas (excluding the U.S.), Middle East and Africa ≥1 GW plants |
| `world-reported-projects.json` | 243 | Worldwide reported energy and computing project records |

## World power plants (218)

- **Compiled from general knowledge**, not from a primary dataset like EIA-860. Each record says so in `capacityBasis`, `sourceOrganization` and `brief`.
- `capacityMW` is an approximate installed generating capacity. It is not output, and it may lag recent retirements, uprates or new units.
- `lat`/`lon` are approximate facility-area locators (`locationPrecision` always contains "approximate"); they are not surveyed coordinates.
- `article` is a Wikipedia search link, a starting point for checking against the operator or national regulator.
- Status defaults to "Operating (general-knowledge reference; recheck current status)". Known exceptions are written into `status`: Zaporizhzhia (occupied, shut down), the other Ukrainian nuclear plants (wartime conditions), Kashiwazaki-Kariwa (largely offline since 2011–12), and the Jiuquan wind base (a regional aggregate, not one plant).
- U.S. plants are excluded here; they stay in the EIA and curated layers.

## Reported projects (243)

- Every record cites a `https://bitcoinversus.tech/` article (Sept–Dec 2026) and keeps that article's own MW scope in `capacityBasis`: IT load, planned electrical capacity, allocated power, contracted firm power, or proposed generation. **These MW figures are not comparable with one another or with plant capacity.**
- Map dots for projects are **approximate town/city references** (`referencePlace`), drawn as hollow amber circles. They are not facility coordinates.
- Projects whose articles name no town (Syntys, Qatar; Ghana National AI Computing Centre; Greenodes, Guinea) have `lat`/`lon` = null and are listed but not plotted. The Monterrey hydro mine and France Mining FM01 moved to the Bitcoin mining file.
- The Helios Solar Park (Malaysia) entry is a proposed generation project (1,000 MWp PV + 1,600 MWh battery) and is categorized as Power generation.

## Rules enforced by the app (`_validate_world_catalog`)

- Plant IDs start with `world-`, project IDs with `world-bv-`; no duplicates across both.
- Plants: ≥1,000 MW, valid coordinates, "approximate" location label, https source, never `United States`.
- Projects: BitcoinVersus.tech source, a known category, MW null or ≥0, and coordinates both present or both null.

## Bitcoin mining sites (`bitcoin-mining-sites.json`, 96)

- Source: a keyword sweep of all 6,736 BitcoinVersus.tech posts through the WordPress.com public API (Dec 5, 2026), followed by reading each candidate article. The original sweep identified 90 records. The Dec 5–21 refresh adds six records and updates seven; 25 now have a reported capacity of 100 MW or more.
- `capacityMW` is the article's figure, or null when none was published. `capacityBasis` says what the figure measures. `status` records operating, planned, proposed, shut-down and converted-to-AI states.
- Coordinates are town or county-seat references, never surveyed mine locations. The 33 sites with no verified locality have `lat`/`lon` = null and are listed but not plotted.
- Combined rows are used only where the article gives a single combined figure (for example CleanSpark Knoxville ×7, Cheyenne ×2, Atlantic Arkansas ×2, MillionMiner ×4). National aggregates and non-Bitcoin (Zcash) mines are excluded.
- Validation: IDs start with `btc-`, a BitcoinVersus.tech article, MW null or ≥0, a state for U.S. sites, and coordinates either both present or both null.

## December 21 editorial refresh

- Reviewed published category archives from December 5–21, 2026: Energy, Data Center News, Bitcoin Mining, Solar, Wind, Nuclear, Natural Gas, Geothermal, Coal, Biomass, Petroleum and Ocean/Emerging Energy (including pagination for the high-volume categories).
- Added 223 reported project records and six mining records; updated seven mining records rather than duplicating them. 159 new non-mining records have approximate locality markers. Existing historical state and operating plant snapshots remain unchanged. Do not interpret project-record counts as distinct land parcels: separate generation, storage or load projects can share a locality; some articles report combined multi-site developments.
- Each record links to a published BitcoinVersus.tech story. Reported status distinguishes proposed, approved, under construction, commissioning, operating, paused and withdrawn; dates are publication dates. Capacities are not added across incompatible scopes, and missing MW or location stays null. No inferred capacity from energy (MWh), throughput, hardware quantities or financing is used.
- Coordinates are approximate city, town, county or regional reference points used only where the article identifies a locality; not surveyed positions. Uncertain or undisclosed localities remain unplotted. Source links are editorial provenance, not independent confirmation of future project completion.
- National totals, general policy, technical studies without identified infrastructure, non-Bitcoin equipment orders without an identified facility, and follow-up coverage of existing catalog entries are not added as new sites. Ongoing editorial review may identify additional projects.
- Category filters include storage, grid/transmission, fuel/heat and emerging energy in addition to generation, computing and mining. The energy-source filter is populated directly from the currently selected catalog.
