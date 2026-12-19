import math
import statistics
from collections import Counter

SIGNIFICANCE_LEVEL = 0.05


def department_code(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefactor)
        return min(1.0, max(0.0, 1.0 - p))
    # Continued fraction (Lentz) for Q(a, x)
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
    return min(1.0, max(0.0, math.exp(log_prefactor) * h))


def chi_square_p_value(chi_square, degrees_of_freedom):
    """Upper-tail p-value of the chi-square distribution."""
    if degrees_of_freedom <= 0:
        return 1.0
    return _regularized_gamma_q(degrees_of_freedom / 2.0, chi_square / 2.0)


class FairnessCalculator:
    """Computes the Z-test (points) and Chi-square test (departments)."""

    def compute(self, employees, winners):
        result = {
            "winner_count": len(winners),
            "mean_points_of_winners": None,
            "overall_mean_points": None,
            "z_statistic": None,
            "z_p_value": None,
            "chi_square": None,
            "chi_square_df": None,
            "chi_square_p_value": None,
            "departments": [],
            "consistent_with_randomness": False,
        }
        total = len(employees)
        winner_total = len(winners)
        if total == 0 or winner_total == 0:
            return result

        scores = [e["score"] for e in employees]
        overall_mean = statistics.fmean(scores)
        winner_mean = statistics.fmean([w["score"] for w in winners])
        sigma = statistics.pstdev(scores)

        if sigma == 0:
            z_value = 0.0
            z_p = 1.0
        else:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(winner_total))
            z_p = math.erfc(abs(z_value) / math.sqrt(2.0))

        headcount = Counter(department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_code(w["employee_id"]) for w in winners)

        chi_square = 0.0
        departments = []
        for code in sorted(headcount):
            proportion = headcount[code] / total
            expected = proportion * winner_total
            observed = winner_counts.get(code, 0)
            if expected > 0:
                chi_square += (observed - expected) ** 2 / expected
            departments.append({
                "code": code,
                "headcount": headcount[code],
                "proportion": proportion,
                "winners": observed,
                "winner_ratio": observed / winner_total,
            })

        degrees = len(headcount) - 1
        chi_p = chi_square_p_value(chi_square, degrees)

        result.update({
            "mean_points_of_winners": winner_mean,
            "overall_mean_points": overall_mean,
            "z_statistic": z_value,
            "z_p_value": z_p,
            "chi_square": chi_square,
            "chi_square_df": degrees,
            "chi_square_p_value": chi_p,
            "departments": departments,
            "consistent_with_randomness": z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL,
        })
        return result
