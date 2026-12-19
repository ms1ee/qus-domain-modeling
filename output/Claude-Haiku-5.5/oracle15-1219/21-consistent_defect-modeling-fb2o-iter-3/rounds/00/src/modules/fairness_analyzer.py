"""Statistical fairness tests: Z-test on points and chi-square test on departments."""

import math
from collections import Counter


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _gser(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gcf(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gser(a, x)
    return _gcf(a, x)


def chi_square_survival(statistic, df):
    """P(X >= statistic) for a chi-square distribution with df degrees of freedom."""
    if df < 1 or statistic <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, statistic / 2.0)))


class FairnessAnalyzer:
    """Computes the statistics used in the fairness report."""

    SIGNIFICANCE_LEVEL = 0.05

    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    def analyze(self, employees, results):
        winners = [winner for group in results.values() for winner in group]
        overall_points = [float(e["score"]) for e in employees]
        winner_points = [float(w["score"]) for w in winners]

        z_statistic, z_p_value = self.z_test(overall_points, winner_points)
        chi_square, chi_df, chi_p_value, department_rows = self.chi_square_test(employees, winners)

        return {
            "total_employees": len(employees),
            "winner_count": len(winners),
            "mean_overall": _mean(overall_points),
            "mean_winners": _mean(winner_points),
            "z_statistic": z_statistic,
            "z_p_value": z_p_value,
            "chi_square": chi_square,
            "chi_df": chi_df,
            "chi_p_value": chi_p_value,
            "department_rows": department_rows,
        }

    def z_test(self, population, sample):
        """Two-sided Z-test comparing the sample mean with the population mean."""
        n = len(sample)
        big_n = len(population)
        if n == 0 or big_n < 2:
            return 0.0, 1.0
        mean_all = _mean(population)
        variance = sum((x - mean_all) ** 2 for x in population) / (big_n - 1)
        sd = math.sqrt(variance)
        if sd == 0:
            return 0.0, 1.0
        z = (_mean(sample) - mean_all) / (sd / math.sqrt(n))
        p_value = math.erfc(abs(z) / math.sqrt(2.0))
        return z, p_value

    def chi_square_test(self, employees, winners):
        """Goodness-of-fit test of department winner counts vs. headcount proportions."""
        population_counts = Counter(self.department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(self.department_code(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)

        chi_square = 0.0
        rows = []
        for code in sorted(population_counts):
            population = population_counts[code]
            population_ratio = population / total_employees
            expected = total_winners * population_ratio
            observed = winner_counts.get(code, 0)
            if expected > 0:
                chi_square += (observed - expected) ** 2 / expected
            rows.append({
                "code": code,
                "population": population,
                "population_ratio": population_ratio,
                "winners": observed,
                "expected": expected,
                "winner_ratio": (observed / total_winners) if total_winners else 0.0,
            })

        df = len(population_counts) - 1
        if total_winners == 0 or df < 1:
            return 0.0, max(df, 0), 1.0, rows
        p_value = chi_square_survival(chi_square, df)
        return chi_square, df, p_value, rows
