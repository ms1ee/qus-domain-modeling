"""Statistical fairness tests: Z-test on participation points and Chi-square on departments."""

import math
from collections import Counter
from statistics import mean, pstdev

from utils.file_utils import get_department

ALPHA = 0.05

_EPS = 3e-12
_FPMIN = 1e-300
_MAX_ITER = 500


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    return gammaincc(df / 2.0, x / 2.0)


def two_sided_z_pvalue(z):
    """Two-sided p-value of a standard normal Z statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


class FairnessAnalyzer:
    """Computes fairness statistics for a lottery draw."""

    def analyze(self, employees, winners):
        """
        employees: full employee list (dicts with name, employee_id, score, tenure).
        winners: unique winning employees (dicts).

        Returns a dict with keys:
          overall_mean, winner_count, winner_mean, z_score, z_p_value,
          departments (list of dict: dept, headcount, share, winners, expected),
          chi2, df, chi2_p_value, overall_consistent (True/False/None).
        Values are None where a test is not applicable.
        """
        total = len(employees)
        scores = [emp["score"] for emp in employees]
        overall_mean = mean(scores) if scores else 0.0
        n = len(winners)

        z_score = None
        z_p = None
        winner_mean = None
        sigma = pstdev(scores) if scores else 0.0
        if n > 0 and sigma > 0:
            winner_mean = mean(w["score"] for w in winners)
            z_score = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
            z_p = two_sided_z_pvalue(z_score)

        headcount = Counter(get_department(emp["employee_id"]) for emp in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        departments = []
        for dept in sorted(headcount):
            share = headcount[dept] / total if total else 0.0
            expected = n * share
            departments.append({
                "dept": dept,
                "headcount": headcount[dept],
                "share": share,
                "winners": winner_counts.get(dept, 0),
                "expected": expected,
            })

        df = len(departments) - 1
        chi2 = None
        chi_p = None
        if n > 0 and df >= 1:
            chi2 = 0.0
            for row in departments:
                if row["expected"] > 0:
                    chi2 += (row["winners"] - row["expected"]) ** 2 / row["expected"]
            chi_p = chi_square_sf(chi2, df)

        p_values = [p for p in (z_p, chi_p) if p is not None]
        overall = None if not p_values else all(p > ALPHA for p in p_values)

        return {
            "overall_mean": overall_mean,
            "winner_count": n,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "z_p_value": z_p,
            "departments": departments,
            "chi2": chi2,
            "df": max(df, 0),
            "chi2_p_value": chi_p,
            "overall_consistent": overall,
        }
