import { readScreenJson } from "./identity-screen-body";

type MappedArea = {name: string; fraction: number};
function exact(value: unknown, fields: string[]): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === fields.length && fields.every(k => Object.hasOwn(value, k));
}
function digest(s: unknown): s is string {
  return typeof s === "string" && s.length === 64 && /^[a-f0-9]+$/.test(s);
}
function captureDate(s: unknown): s is string {
  if (typeof s !== "string" || s.length !== 10 || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s + "T00:00:00Z");
  return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === s;
}
function parseMap(v: unknown) {
  if (!exact(v, ["parcel_id", "snapshot_date", "parcel_source_sha256", "jurisdiction_source_sha256",
    "lot_area_sqft", "mapped_areas", "single_mapped_label"])) return null;
  const {parcel_id, snapshot_date, parcel_source_sha256, jurisdiction_source_sha256,
    lot_area_sqft, mapped_areas, single_mapped_label} = v;
  if (typeof parcel_id !== "string" || parcel_id.length !== 8 || !/^[0-9]+$/.test(parcel_id) ||
    !captureDate(snapshot_date) || !digest(parcel_source_sha256) ||
    (jurisdiction_source_sha256 !== null && !digest(jurisdiction_source_sha256)) ||
    typeof lot_area_sqft !== "number" || !Number.isFinite(lot_area_sqft) || lot_area_sqft <= 0 ||
    !Array.isArray(mapped_areas) || mapped_areas.length > 64 ||
    (jurisdiction_source_sha256 === null && mapped_areas.length !== 0)) return null;
  const areas: MappedArea[] = [];
  for (const a of mapped_areas) {
    if (!exact(a, ["name", "fraction"]) || typeof a.name !== "string" || !a.name ||
      a.name.length > 100 || a.name.trim() !== a.name || /[\p{Cc}\p{Cf}]/u.test(a.name) ||
      a.name <= (areas.at(-1)?.name ?? "") || typeof a.fraction !== "number" ||
      !Number.isFinite(a.fraction) || a.fraction <= 0 || a.fraction > 1 + 1e-9) return null;
    areas.push({name: a.name, fraction: a.fraction});
  }
  // Labels can overlap or leave a gap. A sum of one is neither required nor proof of coverage.
  if (single_mapped_label !== null && (typeof single_mapped_label !== "string" ||
    areas.length !== 1 || areas[0].name !== single_mapped_label || areas[0].fraction < 1 - 1e-9)) return null;
  return {parcel_id, snapshot_date, parcel_source_sha256, jurisdiction_source_sha256,
    lot_area_sqft, mapped_areas: areas, single_mapped_label};
}
export type ParcelMap = NonNullable<ReturnType<typeof parseMap>>;

export async function readParcelMapBody(response: Response, signal: AbortSignal) {
  return parseMap(await readScreenJson(response, 16 * 1024, signal, "decimal"));
}
