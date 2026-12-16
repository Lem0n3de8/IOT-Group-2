import pytest

from app.domain.models import Profile
from app.scoring.aggregate import aggregate
from app.scoring.ahp import matrix_from_pairs, priority_vector
from app.scoring.compliance import compliance

TRAPEZOID = Profile(a=18, b=19, c=21, d=23)  # figure 2 of the brief


@pytest.mark.parametrize(
    "value,expected",
    [(17, 0.0), (18, 0.0), (18.5, 0.5), (19, 1.0), (20, 1.0), (21, 1.0), (22, 0.5), (23, 0.0), (30, 0.0)],
)
def test_trapezoid_boundaries(value, expected):
    assert compliance(value, TRAPEZOID) == pytest.approx(expected)


def test_one_sided_ramp_rising_and_open_right():
    p = Profile(a=20, b=23)  # "at least 20, ideally 23 or more"
    assert compliance(19, p) == 0.0
    assert compliance(21.5, p) == pytest.approx(0.5)
    assert compliance(40, p) == 1.0


def test_not_too_warm_profile():
    p = Profile(c=19, d=22)  # open on the left: anything cool is fine
    assert compliance(5, p) == 1.0
    assert compliance(20.5, p) == pytest.approx(0.5)
    assert compliance(25, p) == 0.0


def test_stale_reading_is_never_compliant():
    assert compliance(20, TRAPEZOID, stale=True) == 0.0


def test_ahp_two_criteria_textbook():
    w, cr = priority_vector([[1, 3], [1 / 3, 1]])
    assert w == pytest.approx([0.75, 0.25])
    assert cr == 0.0


def test_ahp_consistent_three_criteria():
    w, cr = priority_vector([[1, 2, 4], [1 / 2, 1, 2], [1 / 4, 1 / 2, 1]])
    assert w == pytest.approx([4 / 7, 2 / 7, 1 / 7])
    assert cr == pytest.approx(0.0, abs=1e-9)


def test_ahp_inconsistent_matrix_is_reported():
    _, cr = priority_vector([[1, 9, 1 / 9], [1 / 9, 1, 9], [9, 1 / 9, 1]])
    assert cr > 0.1


def test_matrix_from_pairs_implies_reciprocal_and_defaults_to_one():
    m = matrix_from_pairs(["t", "c", "s"], [("t", "c", 3)])
    assert m[0][1] == 3 and m[1][0] == pytest.approx(1 / 3)
    assert m[0][2] == 1 and m[2][2] == 1


def test_matrix_from_pairs_rejects_bad_input():
    with pytest.raises(ValueError):
        matrix_from_pairs(["t", "c"], [("t", "x", 3)])
    with pytest.raises(ValueError):
        matrix_from_pairs(["t", "c"], [("t", "c", 10)])


def test_contributions_sum_to_score():
    score, parts = aggregate({"t": 1.0, "c": 0.5}, {"t": 0.75, "c": 0.25})
    assert score == pytest.approx(0.875)
    assert sum(p.contribution for p in parts) == pytest.approx(score)


def test_a_criterion_cannot_be_compared_with_itself():
    with pytest.raises(ValueError, match="itself"):
        matrix_from_pairs(["a", "b"], [("a", "a", 5)])


def test_contradicting_comparisons_are_refused_but_a_repeated_one_is_not():
    with pytest.raises(ValueError, match="contradict"):
        matrix_from_pairs(["a", "b"], [("a", "b", 3), ("b", "a", 3)])
    assert matrix_from_pairs(["a", "b"], [("a", "b", 3), ("b", "a", 1 / 3)])[0][1] == pytest.approx(3)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0, -2])
def test_comparison_values_that_are_not_on_the_saaty_scale_are_refused(value):
    with pytest.raises(ValueError):
        matrix_from_pairs(["a", "b"], [("a", "b", value)])
