"""Fairness analysis: Z-test on participation points and chi-squared test on department winner ratios."""

import math
import statistics
from collections import Counter

from modules.employee_list import department_code

SIGNIFICANCE_LEVEL = 0.05


def normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for P(a, x); Q = 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction for Q(a, x)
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
        if abs(delta - 1.0) < 1e-15:
            break
    return max(0.0, min(1.0, math.exp(log_prefactor) * h))


def chi_squared_test(observed, expected):
    """Return (chi2 statistic, degrees of freedom, p-value) for the goodness-of-fit test."""
    statistic = 0.0
    used = 0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            statistic += (obs - exp) ** 2 / exp
            used += 1
    df = used - 1
    if df <= 0:
        return statistic, 0, 1.0
    p_value = regularized_gamma_q(df / 2.0, statistic / 2.0)
    return statistic, df, p_value


class FairnessAnalyzer:
    """Compares winners with the overall population."""

    def unique_winners(self, results):
        """Return winners across all prizes, de-duplicated by employee ID, in draw order."""
        seen = set()
        winners = []
        for prize_winners in (results or {}).values():
            for winner in prize_winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        return winners

    def analyze(self, employees, results):
        """Return a dict with the fairness metrics, or None if no winners exist."""
        winners = self.unique_winners(results)
        if not employees or not winners:
            return None

        all_scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores)

        n_all = len(all_scores)
        n_winners = len(winners)
        sample_sd = statistics.stdev(all_scores) if n_all > 1 else 0.0

        if sample_sd == 0:
            z_score = 0.0
            p_value = 1.0 if math.isclose(winner_mean, overall_mean) else 0.0
        else:
            standard_error = sample_sd / math.sqrt(n_winners)
            z_score = (winner_mean - overall_mean) / standard_error
            p_value = 2.0 * (1.0 - normal_cdf(abs(z_score)))

        headcount = Counter(department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_code(w["employee_id"]) for w in winners)
        departments = []
        observed = []
        expected = []
        for code in sorted(headcount):
            winner_count = winner_counts.get(code, 0)
            proportion = headcount[code] / n_all
            observed.append(winner_count)
            expected.append(n_winners * proportion)
            departments.append({
                "code": code,
                "headcount": headcount[code],
                "department_proportion": proportion,
                "winner_count": winner_count,
                "winner_ratio": winner_count / n_winners,
            })

        chi2_statistic, chi2_df, chi2_p_value = chi_squared_test(observed, expected)

        return {
            "winner_count": n_winners,
            "winner_mean_points": winner_mean,
            "overall_mean_points": overall_mean,
            "z_score": z_score,
            "p_value": p_value,
            "chi2_statistic": chi2_statistic,
            "chi2_df": chi2_df,
            "chi2_p_value": chi2_p_value,
            "departments": departments,
        }
