# Public comp evidence discovery — December 8, 2026

Metadata/documentation discovery only: no individual parcel records, owner lists, bulk files or private leads downloaded; no paid request or source activation.

Palm Beach's [official data page](https://pbcpao.gov/departments/public_services.htm) lists free CAMA CSV/fixed-format downloads and record layouts, updated November 2026. This is a concrete alternative to retaining only the top-ranked GIS rows. Next inspect the layout before choosing a bounded extraction; avoid the separate ownership-name export. The page also distinguishes paid custom reports. Public download availability is not a verified retention/redistribution policy for this product.

The assessor's [sales verification explanation](https://pbcpao.gov/departments/residential.htm) describes checking deeds for arm's-length qualification and separately checking property characteristics at the time of sale. That supports our two-record design. It does not license the assessor's underlying MLS material or make current GIS characteristics sale-time evidence.

The [official deed-processing description](https://pbcpao.gov/departments/gis.htm) states an approximate one-to-three-week recording-to-assessor update interval. Retrieval must distinguish sale, recording, source-update and capture dates. A current fetch is not proof that all recent closings are present.

Unresolved before real priced acceptance: sale-level recording identifiers/qualification mappings in the selected format; sale-time product corroboration; permitted retention/display/replay; a reviewed complete search denominator; and qualified analyst adjudication of the chosen parcel and comps. Do not manufacture any of these from this metadata discovery. All five counties remain in scope; this is only the current Palm Beach adapter's next source investigation.

## Florida sale-file freshness check

On December 8, 2026 (Eastern), inspected the three official final 2026 [Florida DOR Sale Data Files](https://www.floridarevenue.com/property/Pages/DataPortal_RequestAssessmentRollGISData.aspx), separately from the earlier Palm Beach discovery. Read the ZIPs in memory. Only archive fingerprints, field names and counts are recorded here. No ownership export, identifiable transaction rows, approved sales or prices were retained.

| County / published ZIP in SDF → 2026F | SHA-256 of ZIP | Rows | First → last sale month in file | Rows in last month |
| --- | --- | ---: | --- | ---: |
| Miami-Dade / Dade 23 Final SDF 2026.zip | `208b3283a0a7c1a623e6619f0d7375f12754dbdb8e680d33343f72cf8713aa03` | 125,117 | Jan 2025 → Sep 2026 | 99 |
| Broward / Broward 16 Final SDF 2026.zip | `afd2ddaa534cf695ecbf4c37bf5a3cab3c35c137506add941c87c976b21d422c` | 118,950 | Jan 2025 → Oct 2026 | 9 |
| Palm Beach / Palm Beach 60 Final SDF 2026.zip | `228e63410c44c102672d214fc6f7c0ec2d0c067daeecd8e9619ab4049ce8839c` | 110,606 | Jan 2025 → Sep 2026 | 1,535 |

Replay: verify the exact archive hash, read the single CSV by header name, require the matching `CO_NO`, and group rows by the integer pair `(SALE_YR, SALE_MO)`. All rows supplied valid months. These are counts of records, not of distinct deeds or acceptable comps; the latest observed month does **not** prove that month is complete. None covers November 2026. For a current screen, corroborate subsequent closings from a permitted recorder source or mark the recent window incomplete.

Each actual CSV includes `PARCEL_ID`, `CLERK_NO`, `OR_BOOK`, `OR_PAGE`, `VI_CD`, `QUAL_CD`, `SALE_PRC`, and `MULTI_PAR_SAL`. The [submission specification](https://floridarevenue.com/property/Documents/2026SDFSummaryTable.pdf) describes field meanings, but the distributed CSV has a different column order; do not parse by position. Reconcile instrument or book/page, bundled transactions, exact date, product at sale and local comparability before pricing. Do not join on sale price alone.
