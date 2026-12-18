import math
import statistics


class FairnessAnalyzer:
    """Computes the statistics used by the fairness report."""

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
            p_value = math.erfc(abs(z_statistic) / math.sqrt(2))  # two-tailed
        else:
            z_statistic = 0.0
            p_value = 1.0

        department_counts = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            department_counts[code] = department_counts.get(code, 0) + 1

        winner_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        department_ratios = []
        for code in sorted(department_counts):
            headcount = department_counts[code]
            proportion = headcount / total if total else 0.0
            won = winner_counts.get(code, 0)
            ratio = won / winner_count if winner_count else 0.0
            department_ratios.append({
                "department_code": code,
                "headcount": headcount,
                "proportion": proportion,
                "winners": won,
                "winner_ratio": ratio,
            })

        return {
            "total_participants": total,
            "winner_count": winner_count,
            "overall_mean_points": overall_mean,
            "winners_mean_points": winners_mean,
            "z_statistic": z_statistic,
            "p_value": p_value,
            "department_ratios": department_ratios,
        }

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
