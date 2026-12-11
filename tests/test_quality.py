"""Ranking measures and their ranges."""
import numpy as np
import pytest

from zenith_papers import quality


def test_wilson():
    lo, hi = quality.wilson(4, 4)
    assert hi == 1 and lo == pytest.approx(0.60, abs=0.01)      # 4 of 4 is not certainty
    lo, hi = quality.wilson(50, 100)
    assert lo == pytest.approx(0.418, abs=0.002) and hi == pytest.approx(0.582, abs=0.002)
    assert quality.wilson(0, 0) is None


def test_depth_range():
    assert quality.depth_range(0.2, 1) == [0.2, 1.0]           # one star: it could be anywhere
    lo, hi = quality.depth_range(0.05, 4)
    assert lo == 0.05 and hi == pytest.approx(0.05 / 0.1 ** 0.25)
    assert quality.depth_range(0.2, 40)[1] < 0.24               # many stars: narrow


def test_pairs():
    rated = [(0, 3), (1, 1), (2, 2), (3, 2)]                    # 3 over 1, 2, 2 right; 1 over 2, 2 wrong
    assert quality.pairs(rated) == (3, 5)


def test_pair_draws_center_on_the_exact_share():
    rng = np.random.default_rng(1)
    rated = [(k, t) for k, t in enumerate(rng.integers(1, 5, 60))]
    right, n = quality.pairs(rated)
    r, p = quality.pair_draws(rated, np.random.default_rng(0))
    assert len(r) == quality.RESAMPLES
    assert np.median(r / p) == pytest.approx(right / n, abs=0.03)


def make(rated, stars):
    return {"rated": rated, "star_depths": stars}


def test_add_measures():
    good = [(k, 4 - k // 10) for k in range(40)]                # perfect order
    lists = quality.add_measures([make(good, [0.01, 0.02]), make([(0, 1)], []), make(good[::-1], [0.5]),
                                  make(good, [0.05, 0.15, 0.3])])
    a, empty, b, c = lists
    assert a["acc"] == 1 and a["acc_trend"] == 1 and a["top10"] == 1 and a["depth"] == 0.02
    assert "acc" not in empty and "top10" not in empty          # nothing to measure: no point
    assert b["acc"] == 1                                         # positions reversed with the tiers: still right
    assert b["top10"] == 0 and b["top10_trend"] == pytest.approx(2 / 3)
    assert c["top20"] == pytest.approx(2 / 3) and c["top20_range"] == quality.wilson(2, 3)
    assert c["top5"] == 0 and a["top5"] == 1                    # 0.05 is not in the first 5 %
    assert c["depth"] == 0.3 and c["depth_trend"] == pytest.approx((0.02 + 0.5 + 0.3) / 3)
    for l in (a, b, c):
        lo, hi = l["acc_range"]
        assert lo <= l["acc"] <= hi
    # the same data: the same ranges
    again = quality.add_measures([make(good, [0.01, 0.02]), make([(0, 1)], []), make(good[::-1], [0.5]),
                                  make(good, [0.05, 0.15, 0.3])])
    assert again[3]["acc_trend_range"] == c["acc_trend_range"]
