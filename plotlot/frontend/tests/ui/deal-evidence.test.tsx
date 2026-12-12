import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ZoningReportData } from "@/lib/api";
import { compareAsk, parcelIssue, reportEnvelope, reportForExport, residualModel } from "@/lib/dealEvidence";
import PropertyIntelligence from "@/components/PropertyIntelligence";
import SiteRiskCard from "@/components/SiteRiskCard";
import DealHeroCard from "@/components/DealHeroCard";
import { ParcelEvidence, ProFormaSection } from "@/components/ReportShared";

function example() {
  return {
    municipality: "Miramar", county: "Broward", zoning_district: "R", confidence: "high",
    property_record: { folio: "001", county: "Broward", lot_size_sqft: 5000 },
    density_analysis: {
      max_units: 2, lot_width_ft: 50, lot_depth_ft: 100, governing_constraint: "density",
    },
    numeric_params: { setback_front_ft: 10, setback_side_ft: 0, setback_rear_ft: 5 },
    extraction_verification: { overall: "verified", offer_is_provisional: false },
    comp_analysis: { adv_per_unit: 500000, comparables: [], unit_comparables: [{ sale_price: 500000 }] },
    pro_forma: {
      gross_development_value: 1000000, hard_costs: 500000, soft_costs: 100000,
      impact_fees: 40000, builder_margin: 200000, builder_margin_pct: 20, max_units: 2,
      adv_per_unit: 500000, adv_source: "comps", max_land_price: 160000,
      cost_per_door: 320000, construction_cost_psf: 250, notes: [],
    },
  } as unknown as ZoningReportData;
}

describe("land deal evidence", () => {
  it("uses finished-unit sales and keeps land-only comparisons out of offers", () => {
    const report = example();
    expect(residualModel(report)).toMatchObject({ available: true, provisional: false });
    expect(reportForExport(report).pro_forma?.max_land_price).toBe(160000);
    const comps = report.comp_analysis!;
    comps.comparables = comps.unit_comparables!;
    comps.unit_comparables = [];
    expect(residualModel(report)).toMatchObject({ available: true, provisional: true });
    expect(reportForExport(report).pro_forma).toBeNull();
  });

  it("blocks a stale pro forma for an unresolved parcel even in an indexed city", () => {
    const report = example();
    report.property_record = null;
    render(<><ParcelEvidence report={report} /><DealHeroCard report={report} dealType="land_deal" /></>);
    expect(screen.getByText(/No property record was resolved/)).toHaveTextContent(/parcel is verified/);
    expect(screen.queryByText(/full zoning coverage/i)).toBeNull();
    expect(screen.queryByText("$160,000")).toBeNull();
    expect(screen.queryByLabelText(/asking price/i)).toBeNull();
    expect(residualModel(report).available).toBe(false);
  });

  it("reconciles the impact fees and margin, then reprices at the seller's ask", () => {
    const report = example();
    const { rerender } = render(<DealHeroCard report={report} dealType="land_deal" />);
    expect(screen.getByText("20.0%")).toBeInTheDocument();
    const input = screen.getByLabelText(/asking price/i);
    fireEvent.change(input, { target: { value: "190,000" } });
    expect(screen.getByText(/\$30,000 above/)).toHaveTextContent(/17\.0%/);
    fireEvent.change(input, { target: { value: "120000" } });
    expect(screen.getByText(/\$40,000 below/)).toHaveTextContent(/24\.0%/);
    fireEvent.change(input, { target: { value: "15,00" } });
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText(/below the residual/)).toBeNull();
    const next = example();
    next.property_record!.folio = "002";
    rerender(<DealHeroCard report={next} dealType="land_deal" />);
    expect(screen.getByLabelText(/asking price/i)).toHaveValue("");
    rerender(<ProFormaSection report={report} />);
    expect(screen.getByText("-$40,000")).toBeInTheDocument();
  });

  it("distinguishes a regional assumption, a land-only comp and a mismatch", () => {
    const report = example();
    const pf = report.pro_forma!;
    expect(reportForExport(report).pro_forma).toBe(pf);
    pf.adv_source = "regional_default";
    expect(reportForExport(report).pro_forma).toBeNull();
    expect(report.pro_forma).toBe(pf);
    expect(residualModel(report)).toMatchObject({ available: true, provisional: true });
    pf.adv_source = "comps_land_value";
    expect(residualModel(report).available).toBe(false);
    pf.adv_source = "comps";
    pf.max_units = 3;
    expect(residualModel(report).available).toBe(false);
    pf.max_units = 2;
    pf.impact_fees = 0;
    expect(residualModel(report).available).toBe(false);
    pf.impact_fees = 40000;
    report.property_record!.zoning_code = "OTHER";
    expect(residualModel(report)).toMatchObject({ available: true, provisional: true });
    expect(reportForExport(report).pro_forma).toBeNull();
    report.property_record!.county = "Palm Beach";
    expect(parcelIssue(report)).toMatch(/county/i);
    expect(residualModel(report).available).toBe(false);
  });

  it("keeps a negative residual visible as a shortfall", () => {
    const report = example();
    report.pro_forma!.hard_costs = 700000;
    report.pro_forma!.max_land_price = -40000;
    render(<DealHeroCard report={report} dealType="land_deal" />);
    expect(screen.getByText("Shortfall")).toBeInTheDocument();
    expect(screen.getByText("-$40,000")).toBeInTheDocument();
    expect(screen.queryByText(/max offer/i)).toBeNull();
    expect(compareAsk(report.pro_forma!, "0")).toMatchObject({ gap: -40000, margin: 16 });
  });

  it("treats unavailable flood and wetland evidence as incomplete", () => {
    const { rerender } = render(<SiteRiskCard siteRisk={{
      flood_zone: null, overall_risk: "low", wetlands: [], has_wetlands: false,
      risk_flags: [], data_sources: [],
    }} />);
    expect(screen.getByText(/Flood zone unavailable/)).toBeInTheDocument();
    expect(screen.queryByText("Low Risk")).toBeNull();
    expect(screen.queryByText("None detected")).toBeNull();
    rerender(<SiteRiskCard siteRisk={{
      flood_zone: { zone: "AE", zone_subtype: "", risk_level: "high", description: "Mapped", in_sfha: true },
      overall_risk: "high", wetlands: [], has_wetlands: false, risk_flags: [], data_sources: [],
    }} />);
    expect(screen.getByText("High Risk")).toBeInTheDocument();
    expect(screen.getByText("AE")).toBeInTheDocument();
  });

  it("does not promise a subdivision or approve an undersized lot", () => {
    const report = example();
    report.numeric_params!.min_lot_area_per_unit_sqft = 6000;
    const { rerender } = render(<PropertyIntelligence report={report} />);
    expect(screen.getByText(/below the area per unit/i)).toBeInTheDocument();
    expect(screen.queryByText(/meets minimum/i)).toBeNull();
    report.numeric_params!.min_lot_area_per_unit_sqft = 2000;
    rerender(<PropertyIntelligence report={{ ...report }} />);
    expect(screen.getByText(/Check subdivision rules/i)).toBeInTheDocument();
    expect(screen.queryByText(/conforming lots/i)).toBeNull();
  });

  it("preserves a zero setback and never infers dimensions from area", () => {
    const report = example();
    expect(reportEnvelope(report)).toMatchObject({ width: 50, depth: 85 });
    report.numeric_params!.setback_side_ft = null;
    expect(reportEnvelope(report)).toBeNull();
    report.numeric_params!.setback_side_ft = 0;
    report.numeric_params!.min_lot_width_ft = 50;
    report.density_analysis!.lot_width_ft = null;
    expect(reportEnvelope(report)).toBeNull();
  });
});
