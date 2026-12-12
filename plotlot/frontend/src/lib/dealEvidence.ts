import type { LandProFormaData, ZoningReportData } from "./api";

function countyKey(county: string) {
  return county?.toLowerCase().replace(/\s+county\s*$/, "").replace(/[\s-]/g, "");
}

export function parcelIssue(report: ZoningReportData) {
  const parcel = report.property_record;
  if (!parcel) {
    return "No property record was resolved. Check the address or county folio. Hold underwriting until the parcel is verified.";
  }
  if (!parcel.folio?.trim()) return "Confirm the parcel ID with the county before underwriting.";
  if (!report.municipality?.trim() || !countyKey(report.county) || !countyKey(parcel.county)) {
    return "Confirm the governing municipality and county before underwriting.";
  }
  if (countyKey(parcel.county) !== countyKey(report.county)) {
    return "The county on the parcel differs from the report. Resolve the jurisdiction before underwriting.";
  }
  if (!report.zoning_district?.trim()) return "Check the parcel against the local zoning map to establish the district.";
  if (report.extraction_verification?.overall === "conflict" ||
      report.extraction_verification?.fields?.some((field) => field.status === "conflict")) {
    return "The zoning values conflict with the cited text. Confirm the governing standard before underwriting.";
  }
  return null;
}

function unavailable(reason: string) {
  return { available: false as const, reason };
}

export function residualModel(report: ZoningReportData) {
  const issue = parcelIssue(report);
  if (issue) return unavailable(issue);
  const pf = report.pro_forma;
  const density = report.density_analysis;
  if (!pf || !density || !Number.isInteger(density.max_units) || density.max_units <= 0) {
    return unavailable("Confirm a positive unit count and development costs to model a residual.");
  }
  if (pf.max_units !== density.max_units) {
    return unavailable("The pro forma and zoning unit counts differ. Recalculate before pricing.");
  }
  if (pf.adv_source === "comps_land_value") {
    return unavailable("Only a land value estimate is available. Supply a finished-unit sale price to calculate a residual.");
  }

  const { gross_development_value: gdv, impact_fees: fees } = pf;
  if (fees == null || !Number.isFinite(pf.max_land_price) || gdv <= 0 || pf.adv_per_unit <= 0 ||
      pf.hard_costs <= 0 || ![gdv, pf.adv_per_unit, pf.hard_costs, pf.soft_costs, fees, pf.builder_margin]
        .every((value) => Number.isFinite(value) && value >= 0)) {
    return unavailable("Check the sale price, cost breakdown and impact fees. Some amounts are missing or invalid.");
  }
  // Reconcile the API response before using its residual anywhere in this report.
  const residual = gdv - pf.hard_costs - pf.soft_costs - fees - pf.builder_margin;
  if (Math.abs(gdv - pf.max_units * pf.adv_per_unit) > 0.01 ||
      (pf.impact_fees_per_unit != null && (!Number.isFinite(pf.impact_fees_per_unit) ||
        pf.impact_fees_per_unit < 0 || Math.abs(fees - pf.max_units * pf.impact_fees_per_unit) > 0.01)) ||
      Math.abs(residual - pf.max_land_price) > 0.01) {
    return unavailable("The development values and costs do not reconcile. Refresh the analysis before pricing.");
  }

  const compBacked = pf.adv_source === "comps" && report.comp_analysis?.adv_per_unit === pf.adv_per_unit &&
    report.comp_analysis.unit_comparables?.some((sale) => Number.isFinite(sale.sale_price) && sale.sale_price > 0);
  const basis = compBacked ? "Comparable sales" : pf.adv_source === "regional_default" ? "Regional estimate"
    : pf.adv_source === "override" ? "Entered estimate" : "Unconfirmed sale value";
  const verifiedYield = density.origin === "local_authority" || report.extraction_verification?.overall === "verified";
  // Local crosswalks can explain a different assessor code. Require confirmation before export.
  const assessorCode = report.property_record?.zoning_code?.trim().toLowerCase();
  const districtDiffers = !!assessorCode && assessorCode !== report.zoning_district.trim().toLowerCase();
  const provisional = report.property_record?.lot_size_source === "geometry" || !compBacked || !verifiedYield || districtDiffers || !!report.extraction_verification?.offer_is_provisional ||
    report.confidence === "low" || !!report.warnings?.length || !!report.extraction_verification?.warnings?.length;
  return { available: true as const, pf, fees, basis, provisional, targetMargin: 100 * pf.builder_margin / gdv };
}

export function compareAsk(pf: LandProFormaData, input: string) {
  const raw = input.trim();
  if (!/^\$?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?$/.test(raw)) return null;
  const amount = Number(raw.replace(/[$,]/g, ""));
  const cents = Math.round(amount * 100);
  if (!Number.isSafeInteger(cents)) return null;
  const gap = (Math.round(pf.max_land_price * 100) - cents) / 100;
  return { gap, margin: 100 * (pf.builder_margin + gap) / pf.gross_development_value };
}

export function reportEnvelope(report: ZoningReportData) {
  const da = report.density_analysis;
  const params = report.numeric_params;
  if (parcelIssue(report) || !da || !params) return null;
  const { lot_width_ft: lotWidth, lot_depth_ft: lotDepth } = da;
  const { setback_front_ft: front, setback_side_ft: side, setback_rear_ft: rear } = params;
  if (lotWidth == null || lotDepth == null || front == null || side == null || rear == null ||
      ![lotWidth, lotDepth, front, side, rear].every((value) => Number.isFinite(value) && value >= 0)) return null;
  const width = lotWidth - 2 * side;
  const depth = lotDepth - front - rear;
  if (width <= 0 || depth <= 0) return null;
  return { lotWidth, lotDepth, front, side, rear, width, depth };
}

// A provisional price can be explored on screen without becoming a quoted offer.
export function reportForExport(report: ZoningReportData) {
  const model = residualModel(report);
  if (!report.pro_forma || (model.available && !model.provisional && model.pf.max_land_price > 0)) return report;
  return { ...report, pro_forma: null, summary: "" };
}
