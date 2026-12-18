"""Fairness statistics for lottery results."""

import math
import statistics


class FairnessAnalyzer:
    """Computes Z-test of winners' participation points and department ratios."""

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

        departments = []
        for code in sorted(headcount):
            proportion = headcount[code] / total
            winner_ratio = winner_counts.get(code, 0) / len(winners)
            departments.append({
                "code": code,
                "headcount": headcount[code],
                "proportion": proportion,
                "winner_ratio": winner_ratio,
            })

        analysis.update({
            "available": True,
            "winners_mean": winners_mean,
            "overall_mean": overall_mean,
            "z_score": z_score,
            "p_value": p_value,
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
