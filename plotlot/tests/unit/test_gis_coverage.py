import pytest
from shapely.geometry import Polygon, box

from plotlot.ingestion.gis_coverage import compare_footprint


SUBJECT = box(0, 0, 10, 10)


@pytest.mark.parametrize(
    ("features", "expected", "labels"),
    [
        ([("A", SUBJECT), ("B", box(10, 0, 12, 10))], "A", {"A"}),
        ([("A", box(0, 0, 2, 10)), ("B", box(2, 0, 10, 10))], None, {"A", "B"}),
        ([("A", box(0, 0, 9.999, 10))], None, {"A"}),
        ([("A", SUBJECT), ("B", SUBJECT)], None, {"A", "B"}),
        ([("A", box(0, 0, 3, 10)), ("A", box(3, 0, 10, 10))], "A", {"A"}),
        ([], None, set()),
    ],
    ids=["edge-touch", "split", "thin-gap", "overlap", "same-label-parts", "no-data"],
)
def test_whole_footprint_or_no_single_label(features, expected, labels):
    result = compare_footprint(SUBJECT, features)
    assert result.single_label == expected
    assert set(dict(result.area_fractions)) == labels


def test_overlapping_parts_of_one_label_do_not_double_count():
    result = compare_footprint(SUBJECT, [("A", SUBJECT), ("A", SUBJECT)])
    assert dict(result.area_fractions) == {"A": 1}


def test_invalid_boundary_is_not_silently_ignored():
    bow_tie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
    with pytest.raises(ValueError, match="polygon"):
        compare_footprint(SUBJECT, [("A", SUBJECT), ("B", bow_tie)])
