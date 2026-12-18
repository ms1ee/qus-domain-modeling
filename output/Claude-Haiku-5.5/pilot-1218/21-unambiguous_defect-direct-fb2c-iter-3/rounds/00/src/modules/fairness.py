"""Fairness statistics: one-sample t-test on points and chi-square test on departments."""

import math
from collections import Counter

ALPHA = 0.05
_FPMIN = 1e-300
_EPS = 1e-14
_MAX_ITER = 500


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def _betacf(a, b, x):
    """Continued fraction for the regularized incomplete beta function."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return h


def regularized_incomplete_beta(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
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
    return math.exp(log_prefix) * h


def student_t_two_sided_p(t_value, df):
    """Two-sided p-value of a Student t statistic."""
    if math.isinf(t_value):
        return 0.0
    x = df / (df + t_value * t_value)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def chi_square_survival(chi2, df):
    """Survival function P(X >= chi2) for a chi-square distribution."""
    return regularized_gamma_upper(df / 2.0, chi2 / 2.0)


class FairnessAnalyzer:
    """Computes fairness statistics for a completed draw."""

    def analyze(self, employees, results):
        winners = self._unique_winners(results)
        mean_test = self._mean_test(employees, winners)
        department_test = self._department_test(employees, winners)

        flagged = [
            test
            for test in (mean_test, department_test)
            if test.get("available") and test.get("significant")
        ]
        available = [
            test for test in (mean_test, department_test) if test.get("available")
        ]
        if not available:
            verdict = "INSUFFICIENT DATA"
        elif flagged:
            verdict = "REVIEW RECOMMENDED"
        else:
            verdict = "REASONABLE"

        return {
            "winner_count": len(winners),
            "alpha": ALPHA,
            "mean_test": mean_test,
            "department_test": department_test,
            "verdict": verdict,
        }

    @staticmethod
    def _unique_winners(results):
        unique = {}
        for winners in results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _mean_test(self, employees, winners):
        if not employees or not winners:
            return {"available": False, "reason": "no winners or empty employee list"}
        n = len(winners)
        if n < 2:
            return {
                "available": False,
                "reason": "fewer than 2 unique winners, mean test not possible",
            }

        all_scores = [e["score"] for e in employees]
        overall_mean = sum(all_scores) / len(all_scores)
        win_scores = [w["score"] for w in winners]
        winner_mean = sum(win_scores) / n
        variance = sum((x - winner_mean) ** 2 for x in win_scores) / (n - 1)
        std = math.sqrt(variance)

        if std == 0.0:
            if winner_mean == overall_mean:
                t_value, p_value = 0.0, 1.0
            else:
                t_value = math.inf if winner_mean > overall_mean else -math.inf
                p_value = 0.0
        else:
            t_value = (winner_mean - overall_mean) / (std / math.sqrt(n))
            p_value = student_t_two_sided_p(t_value, n - 1)

        return {
            "available": True,
            "winner_count": n,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "t_statistic": t_value,
            "degrees_of_freedom": n - 1,
            "p_value": p_value,
            "significant": p_value < ALPHA,
        }

    def _department_test(self, employees, winners):
        if not employees or not winners:
            return {"available": False, "reason": "no winners or empty employee list"}

        total = len(employees)
        n = len(winners)
        dept_totals = Counter(department_of(e["employee_id"]) for e in employees)
        dept_wins = Counter(department_of(w["employee_id"]) for w in winners)

        chi2 = 0.0
        effective_groups = 0
        low_expected = 0
        rows = []
        for dept in sorted(dept_totals):
            share = dept_totals[dept] / total
            expected = n * share
            observed = dept_wins.get(dept, 0)
            rows.append(
                {
                    "department": dept,
                    "observed": observed,
                    "expected": expected,
                    "share": share,
                }
            )
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                effective_groups += 1
            if expected < 5:
                low_expected += 1

        df = effective_groups - 1
        if df < 1:
            return {
                "available": False,
                "reason": "fewer than 2 departments, chi-square test not possible",
            }

        p_value = chi_square_survival(chi2, df)
        return {
            "available": True,
            "winner_count": n,
            "chi_square": chi2,
            "degrees_of_freedom": df,
            "p_value": p_value,
            "significant": p_value < ALPHA,
            "rows": rows,
            "low_expected_departments": low_expected,
        }
