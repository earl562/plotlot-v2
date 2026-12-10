"""Opt-in live county-source smoke, not an underwriting or hosted UI acceptance test."""

import asyncio
import json
from datetime import UTC, datetime

import mlflow

from plotlot.pipeline.comps import find_comparables
from plotlot.property import lookup_property


async def check(county, address, folio, street, zoning):
    row = await lookup_property(address, county, state="FL")
    receipt = {"county": county, "stage": "identity", "ok": False}
    if not row or (row.folio, row.address, row.zoning_code) != (folio, street, zoning):
        return receipt
    if not row.lat or not row.lng or row.lot_size_sqft <= 0:
        return receipt
    sales = await find_comparables(row, state="FL", radius_miles=1, months=12, max_comps=5)
    receipt.update(
        stage="discovery",
        land=len(sales.comparables),
        improved=len(sales.unit_comparables),
        unclassified=len(sales.unclassified_sale_candidates),
    )
    candidates = sales.comparables + sales.unit_comparables + sales.unclassified_sale_candidates
    if sales.estimated_land_value or sales.adv_per_unit is not None or sales.confidence:
        return receipt
    if county == "Broward County" and (
        sales.comparables or sales.unit_comparables or sales.adv_per_unit is not None
    ):
        return receipt
    if not candidates or any(
        not s.parcel_folio
        or s.parcel_folio == folio
        or s.sale_price <= 0
        or not s.sale_date
        or s.distance_miles > 1
        for s in candidates
    ):
        return receipt
    return {**receipt, "ok": True}


async def main():
    mlflow.tracing.disable()
    checks = await asyncio.gather(
        check(
            "Miami-Dade County",
            "171 NE 209th Ter, Miami, FL 33179",
            "3411360033330",
            "171 NE 209 TER",
            "R-1",
        ),
        check(
            "Broward County",
            "100 N Andrews Ave, Fort Lauderdale, FL",
            "504210140030",
            "100 N ANDREWS AVE",
            "RAC-CC",
        ),
    )
    # Negative control: a different property is never acceptable, even if county data change.
    row = await lookup_property("101 SE 1st Ave, Fort Lauderdale, FL", "Broward County", state="FL")
    correct_or_absent = row is None or row.address == "101 SE 1 AVE"
    print(
        json.dumps(
            {
                "observed_utc": datetime.now(UTC).isoformat(),
                "checks": checks,
                "no_wrong_address": correct_or_absent,
                "pricing_verified": False,
            }
        )
    )
    return 0 if all(c["ok"] for c in checks) and correct_or_absent else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
