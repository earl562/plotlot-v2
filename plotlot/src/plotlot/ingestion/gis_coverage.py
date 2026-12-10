"""Compare mapped areas in one known projected CRS, not legal planning authority."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite

from shapely import union_all
from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class MappedCoverage:
    single_label: str | None
    area_fractions: tuple[tuple[str, float], ...]


def require_area_polygon(g: BaseGeometry) -> None:
    if (
        g.geom_type not in {"Polygon", "MultiPolygon"}
        or g.is_empty
        or not g.is_valid
        or not isfinite(g.area)
        or g.area <= 0
    ):
        raise ValueError("expected a nonempty valid area polygon")


def compare_footprint(
    parcel: BaseGeometry, boundaries: Iterable[tuple[str, BaseGeometry]]
) -> MappedCoverage:
    """A single name requires exact whole-parcel coverage and no competing area."""
    require_area_polygon(parcel)
    by_name: dict[str, list[BaseGeometry]] = defaultdict(list)
    for name, feature in boundaries:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("missing boundary name")
        require_area_polygon(feature)
        if parcel.intersects(feature) and not parcel.touches(feature):
            by_name[name].append(feature)

    areas: list[tuple[str, float]] = []
    covered_by = None
    for name, features in sorted(by_name.items()):
        geometry = union_all(features)
        area = geometry.intersection(parcel).area
        if area > 0:
            areas.append((name, area / parcel.area))
            if geometry.covers(parcel):
                covered_by = name
    return MappedCoverage(covered_by if len(areas) == 1 else None, tuple(areas))
