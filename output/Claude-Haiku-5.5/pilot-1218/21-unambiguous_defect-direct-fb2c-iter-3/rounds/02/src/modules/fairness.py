"""Fairness statistics: one-sample z-test on points and chi-square test on departments."""

import math
from collections import Counter

ALPHA = 0.05
_FPMIN = 1e-300
_EPS = 1e-14
_MAX_ITER = 500

MARK_CONSISTENT = "Statistically consistent with randomness"
MARK_NOT_CONSISTENT = "Not statistically consistent with randomness"
MARK_INSUFFICIENT = "INSUFFICIENT DATA"


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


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


def normal_two_sided_p(z_value):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def chi_square_survival(chi2, df):
    """Survival function P(X >= chi2) for a chi-square distribution."""
    return regularized_gamma_upper(df / 2.0, chi2 / 2.0)


class FairnessAnalyzer:
    """Computes fairness statistics and the randomness mark for a completed draw."""

    def analyze(self, employees, results):
        winners = self._unique_winners(results)
        mean_test = self._mean_test(employees, winners)
        department_test = self._department_test(employees, winners)
        mark = self.randomness_mark(mean_test, department_test)

        return {
            "winner_count": len(winners),
            "alpha": ALPHA,
            "mean_test": mean_test,
            "department_test": department_test,
            "verdict": mark,
            "randomness_mark": mark,
        }

    @staticmethod
    def randomness_mark(mean_test, department_test):
        """Mark the result as consistent with randomness when every available test has p > 0.05."""
        available = [
            test for test in (mean_test, department_test) if test.get("available")
        ]
        if not available:
            return MARK_INSUFFICIENT
        if all(test["p_value"] > ALPHA for test in available):
            return MARK_CONSISTENT
        return MARK_NOT_CONSISTENT

    @staticmethod
    def _unique_winners(results):
        unique = {}
        for winners in results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _mean_test(self, employees, winners):
        """One-sample z-test: winners' mean points vs. overall mean points.

        The population standard deviation of all employees is used as sigma.
        """
        if not employees or not winners:
            return {"available": False, "reason": "no winners or empty employee list"}

        all_scores = [e["score"] for e in employees]
        total = len(all_scores)
        overall_mean = sum(all_scores) / total
        population_var = sum((x - overall_mean) ** 2 for x in all_scores) / total
        sigma = math.sqrt(population_var)

        n = len(winners)
        win_scores = [w["score"] for w in winners]
        winner_mean = sum(win_scores) / n

        if sigma == 0.0:
            if winner_mean == overall_mean:
                z_value, p_value = 0.0, 1.0
            else:
                z_value = math.inf if winner_mean > overall_mean else -math.inf
                p_value = 0.0
        else:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
            p_value = 0.0 if math.isinf(z_value) else normal_two_sided_p(z_value)

        return {
            "available": True,
            "winner_count": n,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "population_std": sigma,
            "z_statistic": z_value,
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
