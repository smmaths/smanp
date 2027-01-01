"""MACBETH basic scale from qualitative differences.

Categories run from very weak to extreme. A judgment may name one category or a
run of neighbouring categories.

Formulation
-----------
Let s_i be the score of option i.

* Equal pairs: s_i = s_j.
* A over B in categories covering ranks r_low to r_high:
  r_low - 1 < s_A - s_B <= r_high, except extreme which is only a lower bound
  s_A - s_B > 5.
* Scores stay nonnegative.

The solver first minimizes the maximum nonnegative score, anchoring the worst at zero. It then finds the minimum and maximum
feasible score of each option. The representative scale minimises the sum of
absolute deviations from those midpoints, so the chosen vector is jointly
feasible. SMAnp then normalizes the scores.

All-equal judgments return equal scores. Separate coordinate midpoints are not
used as the reported scale.
"""

from scipy.optimize import linprog

CATEGORIES = (
    "very weak",
    "weak",
    "moderate",
    "strong",
    "very strong",
    "extreme",
)
INDEX = {name: i + 1 for i, name in enumerate(CATEGORIES)}
EPS = 1e-6
TOL = 1e-8


def _bounds(categories):
    ranks = sorted(INDEX[name] for name in categories)
    if ranks != list(range(ranks[0], ranks[-1] + 1)):
        raise ValueError("Categories must be successive")
    low = ranks[0] - 1
    high = ranks[-1]
    return low, high


def _constraints(option_ids, pairs):
    index = {oid: i for i, oid in enumerate(option_ids)}
    n = len(option_ids)
    a_ub, b_ub, a_eq, b_eq = [], [], [], []
    for key, judgment in pairs.items():
        left, right = key.split("|", 1)
        if judgment.get("equal"):
            row = [0.0] * n
            row[index[left]] = 1
            row[index[right]] = -1
            a_eq.append(row)
            b_eq.append(0.0)
            continue
        better = judgment["better"]
        worse = right if better == left else left
        bi, wi = index[better], index[worse]
        low, high = _bounds(judgment["categories"])
        row = [0.0] * n
        row[bi] = -1
        row[wi] = 1
        a_ub.append(row)
        b_ub.append(-(low + EPS))
        row = [0.0] * n
        row[bi] = 1
        row[wi] = -1
        if high < 6:
            a_ub.append(row)
            b_ub.append(high)
    return a_ub, b_ub, a_eq, b_eq


def _solve(c, a_ub, b_ub, a_eq, b_eq, bounds):
    return linprog(
        c,
        A_ub=a_ub or None,
        b_ub=b_ub or None,
        A_eq=a_eq or None,
        b_eq=b_eq or None,
        bounds=bounds,
        method="highs",
        options={"primal_feasibility_tolerance": 1e-9},
    )


def solve_scale(option_ids, pairs):
    n = len(option_ids)
    a_ub, b_ub, a_eq, b_eq = _constraints(option_ids, pairs)
    # Minimize the span using an auxiliary upper bound t on every score.
    # Translation invariance and nonnegative scores anchor the minimum at zero.
    rows = [row + [0.0] for row in a_ub]
    for i in range(n):
        row = [0.0] * n + [-1.0]
        row[i] = 1
        rows.append(row)
    probe = _solve([0.0] * n + [1.0], rows, b_ub + [0.0] * n,
                   [row + [0.0] for row in a_eq], b_eq, [(0, None)] * (n + 1))
    if probe.status == 2:
        return None
    if not probe.success:
        raise RuntimeError(probe.message)
    if all(judgment.get("equal") for judgment in pairs.values()):
        return {oid: 1.0 for oid in option_ids}
    bounds = [(0, float(probe.fun))] * n
    lows, highs, mids = [], [], []
    for i in range(n):
        c = [0.0] * n
        c[i] = 1
        lo = _solve(c, a_ub, b_ub, a_eq, b_eq, bounds)
        hi = _solve([-v for v in c], a_ub, b_ub, a_eq, b_eq, bounds)
        if not lo.success or not hi.success:
            raise RuntimeError("Failed to find scale ranges")
        lows.append(float(lo.fun))
        highs.append(float(-hi.fun))
        mids.append((lows[-1] + highs[-1]) / 2)
    # Variables: scores s[0:n] and deviations d[0:n].
    size = 2 * n
    c = [0.0] * n + [1.0] * n
    extra_ub = [row + [0.0] * n for row in a_ub]
    extra_b = list(b_ub)
    extra_eq = [row + [0.0] * n for row in a_eq]
    for i in range(n):
        row = [0.0] * size
        row[i] = 1
        row[n + i] = -1
        extra_ub.append(row)
        extra_b.append(mids[i])
        row = [0.0] * size
        row[i] = -1
        row[n + i] = -1
        extra_ub.append(row)
        extra_b.append(-mids[i])
    extra_bounds = bounds + [(0, None)] * n
    chosen = _solve(c, extra_ub, extra_b, extra_eq, b_eq, extra_bounds)
    if not chosen.success:
        raise RuntimeError(chosen.message)
    scores = {oid: float(chosen.x[i]) for i, oid in enumerate(option_ids)}
    if not feasible(option_ids, pairs, scores):
        raise RuntimeError("Scale failed independent constraint checks")
    return scores


def feasible(option_ids, pairs, scores, tol=TOL):
    for key, judgment in pairs.items():
        left, right = key.split("|", 1)
        if judgment.get("equal"):
            if abs(scores[left] - scores[right]) > tol:
                return False
            continue
        better = judgment["better"]
        worse = right if better == left else left
        diff = scores[better] - scores[worse]
        low, high = _bounds(judgment["categories"])
        if diff + tol < low + EPS:
            return False
        if high < 6 and diff - tol > high:
            return False
    return True


def next_categories(categories, step):
    """Shift a contiguous run by one category. Return None if it leaves the scale."""
    ranks = sorted(INDEX[name] for name in categories)
    moved = [rank + step for rank in ranks]
    if moved[0] < 1 or moved[-1] > 6:
        return None
    return [CATEGORIES[rank - 1] for rank in moved]
