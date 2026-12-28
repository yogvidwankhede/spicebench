"""Exact power of the two-sided exact McNemar test, used to size the feedback experiment.

    python -m spicebench.power --feedback 0.15 --blind 0.07 --n 200 300 400

`--feedback` is the share of tasks that only the feedback condition solves, `--blind` the share that
only blind retry solves. Tasks that both or neither solve do not enter the test.
"""
import argparse
from math import exp, lgamma, log


def _pmf(k, n, p):
    if p <= 0:
        return float(k == 0)
    if p >= 1:
        return float(k == n)
    return exp(lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1) + k * log(p) + (n - k) * log(1 - p))


def _critical(m, alpha):
    """Largest smaller-count that rejects with m discordant pairs, or -1 if nothing does."""
    total, term, k, limit = 0, 1, 0, alpha * 2 ** m / 2
    while 2 * k < m and total + term < limit:
        total += term
        term = term * (m - k) // (k + 1)
        k += 1
    return k - 1


def power(n, feedback, blind, alpha=0.05):
    discordant = feedback + blind
    if not discordant:
        return 0.0
    share = feedback / discordant
    out = 0.0
    for m in range(n + 1):
        weight = _pmf(m, n, discordant)
        if weight < 1e-12:
            continue
        c = _critical(m, alpha)
        out += weight * sum(_pmf(k, m, share) + _pmf(m - k, m, share) for k in range(c + 1))
    return out


def smallest_n(feedback, blind, target=0.8, step=10, limit=10_000):
    return next((n for n in range(step, limit + 1, step) if power(n, feedback, blind) >= target), None)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--feedback", type=float, required=True)
    p.add_argument("--blind", type=float, required=True)
    p.add_argument("--n", type=int, nargs="*", default=[])
    a = p.parse_args()
    for n in a.n:
        print(f"n={n}: power {power(n, a.feedback, a.blind):.3f}")
    print(f"smallest n (steps of 10) with power 0.8: {smallest_n(a.feedback, a.blind)}")


if __name__ == "__main__":
    main()
