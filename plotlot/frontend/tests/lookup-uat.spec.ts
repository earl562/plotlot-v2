import { expect, gotoHome, runLookupFlow, stubAnalyzeStream, test } from "./helpers";
import { CANONICAL_LEAD_SAMPLES } from "./canonical-lead-samples";

function resultFor(lead: (typeof CANONICAL_LEAD_SAMPLES)[number]) {
  return {
    address: lead.address,
    formatted_address: lead.address,
    municipality: lead.municipality,
    county: lead.countyLabel,
    lat: 26.1,
    lng: -80.2,
    zoning_district: "PUBLIC-SAMPLE",
    zoning_description: "Recorded public lead-list zoning fixture",
    allowed_uses: ["Residential"],
    conditional_uses: [],
    prohibited_uses: [],
    setbacks: { front: "25 ft", side: "7.5 ft", rear: "20 ft" },
    max_height: "35 ft",
    max_density: "8 du/ac",
    floor_area_ratio: "0.5",
    lot_coverage: "40%",
    min_lot_size: "5,000 sqft",
    parking_requirements: "2 spaces per dwelling unit",
    property_record: null,
    numeric_params: null,
    density_analysis: {
      max_units: 1,
      governing_constraint: "Recorded public sample",
      constraints: [],
      lot_size_sqft: 5000,
      buildable_area_sqft: null,
      lot_width_ft: null,
      lot_depth_ft: null,
      max_gla_sqft: null,
      confidence: "high",
      notes: [],
    },
    comp_analysis: null,
    pro_forma: null,
    summary: "Canonical public lead-list sample completed.",
    sources: [],
    confidence: "high",
    source_refs: [],
    confidence_warning: null,
    suggested_next_steps: [],
  };
}

test.describe("canonical stubbed lookup UAT", () => {
  for (const lead of CANONICAL_LEAD_SAMPLES) {
    test(`${lead.municipalityLane} completes with a terminal SSE result`, async ({ page }) => {
      await gotoHome(page);
      await stubAnalyzeStream(page, {
        statuses: [
          { step: "geocoding", message: "Resolving address...", complete: true },
        ],
        result:
          process.env.PLOTLOT_QUALITY_MUTATION === "missing-terminal-sse" &&
          lead.municipalityLane === "miami"
            ? undefined
            : resultFor(lead),
      });

      await runLookupFlow(page, lead.address);

      const report = page.getByTestId("report-root");
      await expect(report).toBeVisible();
      await expect(report.getByRole("heading", { name: lead.address, exact: true })).toBeVisible();
      // An SSE success can still lack a parcel. Do not promote its synthetic yield.
      await expect(report.getByText(/No property record was resolved/)).toBeVisible();
      await expect(report.getByText("Recorded public sample")).toHaveCount(0);
      await expect(report.getByLabel(/asking price/i)).toHaveCount(0);
      await expect(report.getByRole("button", { name: "PDF" })).toBeDisabled();
      await expect(
        report.getByText(`${lead.municipality}, ${lead.countyLabel} County`),
      ).toBeVisible();
    });
  }
});

test("report navigation does not automatically request optional AI illustrations", async ({ page }) => {
  // Given a synthetic report with drawable capacity, but no image-provider credentials.
  const lead = CANONICAL_LEAD_SAMPLES[0];
  const report = resultFor(lead);
  let renderRequests = 0;
  await page.route("**/api/v1/render/building", async (route) => {
    renderRequests += 1;
    await route.fulfill({ status: 503, json: { detail: "Image provider unavailable" } });
  });
  await gotoHome(page);
  await stubAnalyzeStream(page, {
    result: {
      ...report,
      zoning_description: "Synthetic illustration opt-in fixture",
      lat: null,
      lng: null,
      property_record: {
        folio: "SYNTHETIC-001", county: lead.countyLabel, lot_size_sqft: 10_000,
        zoning_code: report.zoning_district, lot_dimensions: "100 x 100",
      },
      numeric_params: { setback_front_ft: 20, setback_rear_ft: 5, setback_side_ft: 10 },
      pro_forma: {
        max_units: 1, gross_development_value: 1_000_000, adv_per_unit: 1_000_000,
        adv_source: "regional_default", hard_costs: 500_000, soft_costs: 100_000,
        impact_fees: 40_000, builder_margin: 200_000, max_land_price: 160_000,
        cost_per_door: 640_000, construction_cost_psf: 250, notes: [],
      },
      density_analysis: {
        ...report.density_analysis,
        lot_size_sqft: 10_000,
        lot_width_ft: 100,
        lot_depth_ft: 100,
        buildable_area_sqft: 6_000,
      },
    },
  });
  await runLookupFlow(page, lead.address);
  await expect(page.getByTestId("report-root")).toBeVisible();

  await expect(page.getByText("Recorded public sample")).toBeVisible();
  await expect(page.getByText(/Preliminary scenario/)).toBeVisible();
  await page.getByLabel(/asking price/i).fill("190,000");
  await expect(page.getByText(/\$30,000 above the residual/)).toContainText("17.0%");

  // When the analyst visits every report tab and returns to the illustration panel.
  for (const tab of ["Property", "Zoning", "Analysis", "Deal", "Analysis"]) {
    await page.getByRole("tab", { name: tab, exact: true }).click();
    await expect(page.getByTestId(`report-section-${tab.toLowerCase()}`)).toBeVisible();
  }

  // Then optional generation stays idle and the existing console-error gate remains strict.
  await expect(page.getByRole("button", { name: "Generate AI views" })).toBeVisible();
  expect(renderRequests).toBe(0);
});
