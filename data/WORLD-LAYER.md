# World atlas layer — provenance (December 5, 2026)

## Files

| File | Records | Content |
|---|---:|---|
| `world-1gw-01.json` | 83 | Asia-Pacific ≥1 GW power plants |
| `world-1gw-02.json` | 83 | Europe & Central Asia ≥1 GW power plants (incl. Russia, Turkey) |
| `world-1gw-03.json` | 52 | Americas (excluding the U.S.), Middle East and Africa ≥1 GW plants |
| `world-reported-projects.json` | 20 | Non-U.S. projects reported by BitcoinVersus.tech |

## World power plants (218)

- **Compiled from general knowledge**, not from a primary dataset like EIA-860. Each record says so in `capacityBasis`, `sourceOrganization` and `brief`.
- `capacityMW` is an approximate installed generating capacity. It is not output, and it may lag recent retirements, uprates or new units.
- `lat`/`lon` are approximate facility-area locators (`locationPrecision` always contains "approximate"); they are not surveyed coordinates.
- `article` is a Wikipedia search link, a starting point for checking against the operator or national regulator.
- Status defaults to "Operating (general-knowledge reference; recheck current status)". Known exceptions are written into `status`: Zaporizhzhia (occupied, shut down), the other Ukrainian nuclear plants (wartime conditions), Kashiwazaki-Kariwa (largely offline since 2011–12), and the Jiuquan wind base (a regional aggregate, not one plant).
- U.S. plants are excluded here; they stay in the EIA and curated layers.

## Reported projects (22)

- Every record cites a `https://bitcoinversus.tech/` article (Sept–Dec 2026) and keeps that article's own MW scope in `capacityBasis`: IT load, planned electrical capacity, allocated power, contracted firm power, or proposed generation. **These MW figures are not comparable with one another or with plant capacity.**
- Map dots for projects are **approximate town/city references** (`referencePlace`), drawn as hollow amber circles. They are not facility coordinates.
- Projects whose articles name no town (Syntys, Qatar; Ghana National AI Computing Centre; Greenodes, Guinea) have `lat`/`lon` = null and are listed but not plotted. The Monterrey hydro mine and France Mining FM01 moved to the Bitcoin mining file.
- The Helios Solar Park (Malaysia) entry is a proposed generation project (1,000 MWp PV + 1,600 MWh battery) and is categorized as Power generation.

## Rules enforced by the app (`_validate_world_catalog`)

- Plant IDs start with `world-`, project IDs with `world-bv-`; no duplicates across both.
- Plants: ≥1,000 MW, valid coordinates, "approximate" location label, https source, never `United States`.
- Projects: BitcoinVersus.tech source, a known category, MW null or ≥0, and coordinates both present or both null.

## Bitcoin mining sites (`bitcoin-mining-sites.json`, 90)

- Source: a keyword sweep of all 6,736 BitcoinVersus.tech posts through the WordPress.com public API (Dec 5, 2026), followed by reading each candidate article. Every identifiable Bitcoin mining site or campus is included, whatever its size; 24 are at 100 MW or more.
- `capacityMW` is the article's figure, or null when none was published. `capacityBasis` says what the figure measures. `status` records operating, planned, proposed, shut-down and converted-to-AI states.
- Coordinates are town or county-seat references, never surveyed mine locations. The 32 sites with no disclosed town have `lat`/`lon` = null and are listed but not plotted.
- Combined rows are used only where the article gives a single combined figure (for example CleanSpark Knoxville ×7, Cheyenne ×2, Atlantic Arkansas ×2, MillionMiner ×4). National aggregates and non-Bitcoin (Zcash) mines are excluded.
- Validation: IDs start with `btc-`, a BitcoinVersus.tech article, MW null or ≥0, a state for U.S. sites, and coordinates either both present or both null.
