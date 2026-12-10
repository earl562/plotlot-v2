"""Independent offline cents reference. All transactions and costs are invented."""

import json
from fractions import Fraction
from random import Random
from statistics import quantiles


def quartiles(values):
    if len(values) < 2:
        return None
    qs = quantiles(values, n=4, method="inclusive")
    cents = [int(q + Fraction(1, 2)) for q in qs]  # nonnegative; ties round up
    return cents if max(cents) <= 2**53 - 1 else None


def case(subject, sales, costs, profit, cap):
    land = quartiles([Fraction(price * subject, area) for price, area in sales])
    sellout = quartiles([Fraction(price) for price, _ in sales])
    economics = None
    if sellout is not None:
        residual = [value - sum(costs) - profit for value in sellout]
        maximum = [
            min(cap, value) if min(cap, value) > 0 else None for value in residual
        ]
        positives = sum(value is not None for value in maximum)
        economics = dict(
            kind={0: "no-bid", 3: "positive"}.get(positives, "mixed"),
            residual=residual,
            maximum=maximum,
            nonLandCents=sum(costs),
        )
    return dict(
        subject=subject,
        sales=sales,
        costs=costs,
        profit=profit,
        cap=cap,
        land=land,
        sellout=sellout,
        economics=economics,
    )


def corpus():
    # Exact zero, half cents, fractional land normalization, overflow, and missing evidence.
    for subject, sales in [
        (3, [(3, 2), (1, 1)]),
        (1, [(2, 1), (4, 1)]),
        (1_000_000, [(10**12, 1), (10**12 - 1, 1)]),
        (1, [(3, 1)]),
        (1, []),
    ]:
        yield case(subject, sales, [0] * 8, 0, 3)
    rng = Random(1729)
    for size in range(2, 18):
        sales = [
            (rng.randrange(5000, 50000), rng.randrange(1, 1000)) for _ in range(size)
        ]
        costs = [rng.randrange(1, 70) for _ in range(8)]
        subject = rng.randrange(1, 1000)
        # Below, at, and above funding / zero-residual boundaries.
        base = quartiles([Fraction(price) for price, _ in sales])[1]
        for profit, cap in [
            (0, 0),
            (0, base),
            (base - sum(costs), 10**6),
            (50000, 10**6),
        ]:
            yield case(subject, sales, costs, profit, cap)


if __name__ == "__main__":
    print(json.dumps(list(corpus()), separators=(",", ":")))
