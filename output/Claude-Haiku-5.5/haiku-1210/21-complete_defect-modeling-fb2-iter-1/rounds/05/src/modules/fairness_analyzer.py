import math
import statistics


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x == 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(500):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 500):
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


def chi_square_survival(statistic, degrees_of_freedom):
    """P(X >= statistic) for a chi-squared distribution."""
    if degrees_of_freedom < 1:
        return 1.0
    return _gammaincc(degrees_of_freedom / 2.0, statistic / 2.0)


class FairnessAnalyzer:
    """Computes the statistics used by the fairness report."""

    SIGNIFICANCE_LEVEL = 0.05

    def analyze(self, employees, results):
        total = len(employees)
        winners = self.unique_winners(results)
        winner_count = len(winners)

        overall_scores = [employee["score"] for employee in employees]
        overall_mean = sum(overall_scores) / total if total else 0.0
        winners_mean = (sum(w["score"] for w in winners) / winner_count) if winner_count else 0.0

        # Z-test: sample mean of winners vs overall mean, using the overall standard deviation.
        if total > 1:
            overall_sd = statistics.stdev(overall_scores)
        else:
            overall_sd = 0.0

        if winner_count > 0 and overall_sd > 0:
            z_statistic = (winners_mean - overall_mean) / (overall_sd / math.sqrt(winner_count))
            z_p_value = math.erfc(abs(z_statistic) / math.sqrt(2))  # two-tailed
        else:
            z_statistic = 0.0
            z_p_value = 1.0

        department_counts = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            department_counts[code] = department_counts.get(code, 0) + 1

        winner_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        department_ratios = []
        chi_square = 0.0
        for code in sorted(department_counts):
            headcount = department_counts[code]
            proportion = headcount / total if total else 0.0
            won = winner_counts.get(code, 0)
            ratio = won / winner_count if winner_count else 0.0
            expected = winner_count * proportion
            if expected > 0:
                chi_square += (won - expected) ** 2 / expected
            department_ratios.append({
                "department_code": code,
                "headcount": headcount,
                "proportion": proportion,
                "winners": won,
                "expected_winners": expected,
                "winner_ratio": ratio,
            })

        degrees_of_freedom = max(len(department_counts) - 1, 0)
        if winner_count > 0 and degrees_of_freedom >= 1:
            chi_p_value = chi_square_survival(chi_square, degrees_of_freedom)
        else:
            chi_square = 0.0
            chi_p_value = 1.0

        randomness_score, randomness_verdict = self._randomness_marking(
            winner_count, z_p_value, chi_p_value
        )

        return {
            "total_participants": total,
            "winner_count": winner_count,
            "overall_mean_points": overall_mean,
            "winners_mean_points": winners_mean,
            "z_statistic": z_statistic,
            "p_value": z_p_value,
            "chi_square_statistic": chi_square,
            "chi_square_degrees_of_freedom": degrees_of_freedom,
            "chi_square_p_value": chi_p_value,
            "randomness_score": randomness_score,
            "randomness_verdict": randomness_verdict,
            "department_ratios": department_ratios,
        }

    def _randomness_marking(self, winner_count, z_p_value, chi_p_value):
        """Automatic randomness marking.

        Each test contributes 50 points when its p-value is at least the
        significance level. The verdict is PASS only with a full score.
        """
        if winner_count == 0:
            return 0, "N/A"
        score = 0
        if z_p_value >= self.SIGNIFICANCE_LEVEL:
            score += 50
        if chi_p_value >= self.SIGNIFICANCE_LEVEL:
            score += 50
        verdict = "PASS" if score == 100 else "FAIL"
        return score, verdict

    @staticmethod
    def unique_winners(results):
        """Unique winners across all prizes, in draw order."""
        seen = set()
        unique = []
        for winners in results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique
