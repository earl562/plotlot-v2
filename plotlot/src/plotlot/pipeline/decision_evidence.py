"""One evidence check for the batch screener and both property tool adapters."""

import math
from dataclasses import dataclass

from plotlot.core.types import LandProForma, ZoningReport


@dataclass(frozen=True)
class DecisionEvidence:
    units: int | None
    yield_verified: bool
    parcel_issue: str = ""
    residual_issue: str = ""
    residual: float | None = None
    basis: str = "unavailable"
    provisional: bool = True


def county_key(value: str) -> str:
    name = (value or "").strip().casefold().removesuffix(" county")
    return "".join(name.replace("-", " ").split())


def _parcel_issue(report: ZoningReport) -> str:
    prop = report.property_record
    if not prop or not (prop.folio or "").strip():
        return "Confirm the parcel ID with the county before underwriting."
    if (
        not (report.municipality or "").strip()
        or not county_key(report.county)
        or not county_key(prop.county)
    ):
        return "Confirm the governing municipality and county."
    if county_key(prop.county) != county_key(report.county):
        return "Parcel and report counties conflict. Verify jurisdiction."
    if not (report.zoning_district or "").strip():
        return "Confirm the zoning district against the local map."
    ver = report.extraction_verification
    if ver and (
        ver.overall == "conflict" or any(field.status == "conflict" for field in ver.fields)
    ):
        return "Zoning evidence conflicts. Verify the governing standard."
    return ""


def _pricing_issue(pf: LandProForma | None, units: int | None) -> str:
    if not pf or not units or units < 0 or pf.max_units != units:
        return "Confirm a positive unit count matching the pro forma."
    if pf.adv_source == "comps_land_value":
        return "Land sales alone cannot establish finished-unit value."
    gdv = pf.gross_development_value
    amounts = (
        gdv,
        pf.adv_per_unit,
        pf.hard_costs,
        pf.soft_costs,
        pf.impact_fees,
        pf.impact_fees_per_unit,
        pf.builder_margin,
    )
    if (
        not all(isinstance(v, (int, float)) and math.isfinite(v) and v >= 0 for v in amounts)
        or not gdv
        or not pf.adv_per_unit
        or not pf.hard_costs
        or pf.max_land_price is None
        or not math.isfinite(pf.max_land_price)
    ):
        return "Confirm finished-unit sale price, construction costs and fees."
    residual = gdv - pf.hard_costs - pf.soft_costs - pf.impact_fees - pf.builder_margin
    if (
        abs(gdv - units * pf.adv_per_unit) > 0.01
        or abs(pf.impact_fees - units * pf.impact_fees_per_unit) > 0.01
        or abs(residual - pf.max_land_price) > 0.01
    ):
        return "Sales, costs, fees and residual do not reconcile. Recalculate before pricing."
    return ""


def assess_decision(report: ZoningReport) -> DecisionEvidence:
    """Permit an estimate only when parcel evidence and the complete cash flow agree."""
    parcel_issue = _parcel_issue(report)
    if parcel_issue:
        return DecisionEvidence(None, False, parcel_issue, parcel_issue)
    density = report.density_analysis
    prop = report.property_record
    ver = report.extraction_verification
    units = (
        density.max_units
        if density
        and type(density.max_units) is int
        and density.max_units >= 0
        and density.governing_constraint not in {"insufficient_data", "no_lot_data"}
        and density.max_gla_sqft is None
        else None
    )
    verified = bool(
        units is not None
        and density
        and prop
        and prop.lot_size_source != "geometry"
        and not (ver and ver.offer_is_provisional)
        and (density.origin == "local_authority" or (ver and ver.overall == "verified"))
    )
    pf = report.pro_forma
    issue = _pricing_issue(pf, units)
    if issue or not pf:
        return DecisionEvidence(units, verified, residual_issue=issue)

    basis = pf.adv_source or "unspecified"
    comps = report.comp_analysis
    # Land sales and improved sales come from separate provider result sets.
    if basis == "comps" and not (
        comps
        and comps.adv_per_unit == pf.adv_per_unit
        and any(math.isfinite(s.sale_price) and s.sale_price > 0 for s in comps.unit_comparables)
    ):
        basis = "unconfirmed"
    code = (prop.zoning_code or "").strip().casefold() if prop else ""
    provisional = bool(
        not verified
        or basis != "comps"
        or (code and code != report.zoning_district.strip().casefold())
        or report.confidence == "low"
        or report.warnings
        or (ver and ver.warnings)
    )
    return DecisionEvidence(
        units, verified, residual=pf.max_land_price, basis=basis, provisional=provisional
    )
