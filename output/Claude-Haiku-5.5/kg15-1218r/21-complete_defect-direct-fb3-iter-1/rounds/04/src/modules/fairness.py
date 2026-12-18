"""Fairness analysis: Z-test on winners' points and chi-squared test on department winner ratios."""

import math
import statistics
from collections import Counter

from modules.employee_manager import department_of


def _gammaincc_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x == 0:
        return 1.0
    eps = 1e-12
    fpmin = 1e-300
    gln = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p_value = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - p_value))
    # Continued fraction (Lentz) for Q(a, x)
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return max(0.0, min(1.0, math.exp(-x + a * math.log(x) - gln) * h))


def chi_square_survival(statistic, df):
    """P-value of the chi-squared distribution: P(X >= statistic)."""
    if df <= 0:
        return 1.0
    return _gammaincc_upper(df / 2.0, statistic / 2.0)


class FairnessAnalyzer:
    """Computes fairness statistics for a set of draw results."""

    def analyze(self, employees, results):
        """Return a dictionary of fairness metrics, or None if there are no winners.

        Z-test: compares the mean points of unique winners with the overall mean,
        using the population standard deviation of all employees:
            z = (winner_mean - population_mean) / (population_sd / sqrt(n))
        The two-sided p-value is erfc(|z| / sqrt(2)).

        Chi-squared goodness-of-fit: compares observed department winner counts with
        expected counts n * (department headcount / total headcount):
            chi2 = sum((O - E) ** 2 / E), df = number of departments - 1
        """
        if not employees:
            return None

        winners = []
        seen = set()
        for prize_winners in results.values():
            for winner in prize_winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        if not winners:
            return None

        total = len(employees)
        all_scores = [float(emp["score"]) for emp in employees]
        win_scores = [float(win["score"]) for win in winners]

        population_mean = statistics.fmean(all_scores)
        population_sd = statistics.pstdev(all_scores)
        winner_mean = statistics.fmean(win_scores)
        n = len(win_scores)

        zero_variance = population_sd == 0
        if zero_variance:
            z_value = 0.0
            p_value = 1.0
        else:
            standard_error = population_sd / math.sqrt(n)
            z_value = (winner_mean - population_mean) / standard_error
            p_value = math.erfc(abs(z_value) / math.sqrt(2))

        headcount = Counter(department_of(emp["employee_id"]) for emp in employees)
        winner_counts = Counter(department_of(win["employee_id"]) for win in winners)

        departments = []
        chi_square = 0.0
        for dept in sorted(headcount):
            head = headcount[dept]
            won = winner_counts.get(dept, 0)
            expected = n * head / total
            chi_square += (won - expected) ** 2 / expected
            departments.append({
                "department": dept,
                "headcount": head,
                "headcount_ratio": head / total,
                "winners": won,
                "winner_ratio": won / n,
                "difference": won / n - head / total,
                "expected": expected,
            })

        chi_df = len(departments) - 1
        if chi_df <= 0:
            chi_p_value = 1.0
            chi_square = 0.0
        else:
            chi_p_value = chi_square_survival(chi_square, chi_df)

        return {
            "total_employees": total,
            "winner_count": n,
            "population_mean": population_mean,
            "winner_mean": winner_mean,
            "z": z_value,
            "p_value": p_value,
            "zero_variance": zero_variance,
            "departments": departments,
            "chi_square": chi_square,
            "chi_df": chi_df,
            "chi_p_value": chi_p_value,
        }
