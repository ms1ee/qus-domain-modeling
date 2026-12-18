"""Fairness statistics for lottery results."""

import math
import statistics


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for lower regularized gamma P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p_value)
    # Continued fraction for Q(a, x)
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
    return min(1.0, math.exp(log_prefix) * h)


def chi_squared_p_value(statistic: float, df: int) -> float:
    """Upper-tail p-value of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _gammaincc(df / 2.0, statistic / 2.0)


class FairnessAnalyzer:
    """Computes Z-test of winners' participation points and chi-squared test
    of department winner counts against department proportions."""

    def analyze(self, employees: list[dict], results: dict) -> dict:
        total = len(employees)
        winners = self._unique_winners(results)
        analysis = {
            "available": False,
            "reason": "",
            "total_employees": total,
            "winner_count": len(winners),
            "winners_mean": None,
            "overall_mean": None,
            "z_score": None,
            "p_value": None,
            "chi2_statistic": None,
            "chi2_df": None,
            "chi2_p_value": None,
            "departments": [],
        }
        if total < 2:
            analysis["reason"] = "at least two employees are required for the Z-test."
            return analysis
        if not winners:
            analysis["reason"] = "no winners were drawn."
            return analysis

        overall = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(overall)
        winner_scores = [float(w["score"]) for w in winners]
        winners_mean = statistics.fmean(winner_scores)
        sd = statistics.stdev(overall)
        if sd == 0:
            z_score = 0.0
        else:
            z_score = (winners_mean - overall_mean) / (sd / math.sqrt(len(winners)))
        p_value = math.erfc(abs(z_score) / math.sqrt(2))  # two-tailed

        headcount: dict[str, int] = {}
        for emp in employees:
            code = emp["employee_id"][:2]
            headcount[code] = headcount.get(code, 0) + 1
        winner_counts: dict[str, int] = {}
        for win in winners:
            code = win["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        m = len(winners)
        departments = []
        chi2 = 0.0
        used_categories = 0
        for code in sorted(headcount):
            proportion = headcount[code] / total
            observed = winner_counts.get(code, 0)
            expected = m * proportion
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                used_categories += 1
            departments.append({
                "code": code,
                "headcount": headcount[code],
                "proportion": proportion,
                "winner_ratio": observed / m,
                "observed": observed,
                "expected": expected,
            })
        chi2_df = max(used_categories - 1, 0)
        chi2_p = chi_squared_p_value(chi2, chi2_df)

        analysis.update({
            "available": True,
            "winners_mean": winners_mean,
            "overall_mean": overall_mean,
            "z_score": z_score,
            "p_value": p_value,
            "chi2_statistic": chi2,
            "chi2_df": chi2_df,
            "chi2_p_value": chi2_p,
            "departments": departments,
        })
        return analysis

    @staticmethod
    def _unique_winners(results: dict) -> list[dict]:
        seen: set[str] = set()
        unique: list[dict] = []
        for winners in results.values():
            for win in winners:
                if win["employee_id"] not in seen:
                    seen.add(win["employee_id"])
                    unique.append(win)
        return unique
