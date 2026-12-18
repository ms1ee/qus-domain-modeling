"""Fairness statistics: Z-test on winners' points and chi-squared test on department ratios."""

import math
import statistics


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x)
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_squared_survival(statistic, df):
    """P-value of a chi-squared statistic with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, statistic / 2.0)


class FairnessAnalyzer:
    """Computes fairness metrics for a set of draw results."""

    SIGNIFICANCE_LEVEL = 0.05

    def analyze(self, employees, results):
        employees = list(employees or [])
        scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(scores) if scores else 0.0

        winners = self.unique_winners(results)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores) if winner_scores else 0.0

        z_score, p_value = self._z_test(scores, overall_mean, winner_scores)
        departments = self._department_comparison(employees, winners)
        chi2_statistic, chi2_df, chi2_p_value = self._chi_squared_test(departments, len(winners))

        return {
            "total_employees": len(employees),
            "winner_count": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "chi2_statistic": chi2_statistic,
            "chi2_df": chi2_df,
            "chi2_p_value": chi2_p_value,
            "departments": departments,
            "significant": p_value < self.SIGNIFICANCE_LEVEL and len(winners) > 0,
            "chi2_significant": chi2_p_value < self.SIGNIFICANCE_LEVEL and len(winners) > 0,
        }

    @staticmethod
    def unique_winners(results):
        """Winners across all prizes, each employee counted once, in draw order."""
        seen = set()
        winners = []
        for prize_winners in (results or {}).values():
            for employee in prize_winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    @staticmethod
    def _z_test(scores, overall_mean, winner_scores):
        """Two-sided one-sample Z-test of winners' mean points against the overall mean."""
        n = len(winner_scores)
        if n == 0 or len(scores) < 2:
            return 0.0, 1.0
        sigma = statistics.stdev(scores)
        if sigma == 0:
            return 0.0, 1.0
        z = (statistics.fmean(winner_scores) - overall_mean) / (sigma / math.sqrt(n))
        p = math.erfc(abs(z) / math.sqrt(2))
        return z, p

    @staticmethod
    def _chi_squared_test(departments, total_winners):
        """Goodness-of-fit: observed winners per department vs expected by headcount proportion."""
        categories = [row for row in departments if row["proportion"] > 0]
        df = len(categories) - 1
        if total_winners == 0 or df <= 0:
            return 0.0, max(df, 0), 1.0
        statistic = 0.0
        for row in categories:
            expected = total_winners * row["proportion"]
            if expected > 0:
                statistic += (row["winners"] - expected) ** 2 / expected
        return statistic, df, chi_squared_survival(statistic, df)

    @staticmethod
    def _department_comparison(employees, winners):
        total = len(employees)
        total_winners = len(winners)
        headcounts = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            headcounts[code] = headcounts.get(code, 0) + 1
        winner_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        rows = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            won = winner_counts.get(code, 0)
            rows.append({
                "code": code,
                "headcount": headcount,
                "proportion": (headcount / total) if total else 0.0,
                "winners": won,
                "winner_ratio": (won / total_winners) if total_winners else 0.0,
            })
        return rows
