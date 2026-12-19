"""Fairness statistics: Z-test on participation points and chi-square test on departments."""

import math
from collections import Counter


def department_of(employee: dict) -> str:
    """Department code is the first 2 characters of the employee ID."""
    return employee["employee_id"][:2]


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def chi_square_sf(x: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def two_sided_normal_p(z: float) -> float:
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


class FairnessAnalyzer:
    """Computes fairness statistics for lottery winners against the full employee list."""

    ALPHA = 0.05

    @staticmethod
    def unique_winners(results: dict) -> list:
        """Flatten results into a list of unique winners, preserving first-win order."""
        seen = set()
        winners = []
        for prize_winners in results.values():
            for employee in prize_winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    def z_test_points(self, winners: list, employees: list):
        """Z-test comparing mean points of winners with overall mean points."""
        if not winners or not employees:
            return None
        all_scores = [e["score"] for e in employees]
        overall_mean = sum(all_scores) / len(all_scores)
        sd = math.sqrt(sum((s - overall_mean) ** 2 for s in all_scores) / len(all_scores))
        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        if sd == 0:
            z = 0.0
            p = 1.0
        else:
            se = sd / math.sqrt(len(winner_scores))
            z = (winner_mean - overall_mean) / se
            p = two_sided_normal_p(z)
        return {
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "z": z,
            "p": p,
            "n_winners": len(winners),
        }

    def chi_square_departments(self, winners: list, employees: list):
        """Chi-square test comparing department winner counts with department proportions."""
        if not winners or not employees:
            return None
        total_emp = len(employees)
        dept_counts = Counter(department_of(e) for e in employees)
        win_counts = Counter(department_of(w) for w in winners)
        n_win = len(winners)

        rows = []
        chi2 = 0.0
        for dept in sorted(dept_counts):
            expected = n_win * dept_counts[dept] / total_emp
            observed = win_counts.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            rows.append({
                "department": dept,
                "headcount": dept_counts[dept],
                "share": dept_counts[dept] / total_emp,
                "observed": observed,
                "expected": expected,
                "winner_ratio": observed / n_win,
            })
        df = len(dept_counts) - 1
        p = chi_square_sf(chi2, df) if df > 0 else 1.0
        return {"chi2": chi2, "df": df, "p": p, "rows": rows}

    def evaluate(self, results: dict, employees: list):
        """Return a full fairness evaluation dictionary (or None if there are no winners)."""
        winners = self.unique_winners(results)
        if not winners:
            return None
        z_result = self.z_test_points(winners, employees)
        chi_result = self.chi_square_departments(winners, employees)
        consistent = z_result["p"] > self.ALPHA and chi_result["p"] > self.ALPHA
        return {
            "winners": winners,
            "z": z_result,
            "chi": chi_result,
            "consistent": consistent,
        }
