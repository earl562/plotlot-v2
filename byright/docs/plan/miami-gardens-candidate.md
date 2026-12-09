# Miami Gardens candidate: retrieval checkpoint, not approved underwriting

Input: 171 NE 209th Ter, Miami, FL 33179. An address-prefix query against
[county parcels](https://gisweb.miamidade.gov/arcgis/rest/services/LandManagement/MD_ZoningLandManagementData/MapServer/3)
also returns 171 NE 209 ST (3411360033580). Select 171 NE 209 TER
(3411360033330); never take the first row. Query that folio for its polygon
in EPSG:2236. Intersects and within queries of the full polygon against
[county municipalities](https://gisweb.miamidade.gov/arcgis/rest/services/MD_NSPApp/MapServer/3)
both returned MIAMI GARDENS (MUNICID 34). This identifies the municipal
source to consult; it does not identify the zoning district.

[City Planning](https://miamigardens-fl.gov/213/Planning-Zoning) links to
[the parcel zoning map](https://zoning.gridics.com/us/fl/miami-gardens).
[Development Review](https://miamigardens-fl.gov/216/Zoning-Development-Review)
points to §34-287 for uses and §34-342 for dimensional standards. Do not apply
those tables until a dated parcel-specific district and applicable overlays
are established. City referral is not evidence of automated reuse rights.

Status: discovery only, not an independently approved source snapshot.
No district, yield, comps, or price approved. Do not use this note as a
runtime authority or the historical one-unit fixture as the underwriting oracle.

Adapter replay: the county's [PaGISView layer](https://services.arcgis.com/8Pc9XBTAsYuxx9Ny/ArcGIS/rest/services/PaGISView_gdb/FeatureServer/0)
rejects the former address field and does not publish LEGAL. Using
TRUE_SITE_ADDR_NO_UNIT returned the Terrace folio and LOT_SIZE 7500 (sq ft);
lot dimensions remain unknown. Separate same-folio probes accepted the subject,
bulk lead and sales field lists. Those probes establish schema compatibility,
not the arms-length status or comparability of any sale. Local HTTPS validation
failed for the separate zoning spatial queries; no district was verified.

County GIS cross-check (2026-12-09 01:19 UTC, read-only, TLS verified):
query the parcel layer above by folio 3411360033330 with outSR=2236, then
submit the returned polygon (inSR=2236) to the county's
[Municipal Zoning layer](https://gisweb.miamidade.gov/arcgis/rest/services/LandManagement/MD_Zoning/MapServer/2).
Both esriSpatialRelIntersects and esriSpatialRelWithin returned one feature:
OBJECTID 3809, MUNICID 34, MUNICNAME MIAMI GARDENS, ZONE R-1.
This supports a county-mapped base district independently of the old test
expectation. The service description and copyright text were empty; the
retrieval timestamp is not the map's effective date or a reuse grant.
No overlay determination, city confirmation, or independent reviewer approval.
Do not promote this observation to a unit count or an offer.
