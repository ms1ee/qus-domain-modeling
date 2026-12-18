"""Statistical fairness analysis of lottery winners."""

import math
import statistics
from collections import Counter
from datetime import datetime

from modules.employee_manager import EmployeeManager


class FairnessAnalyzer:
    """Computes a Z-test on participation points and department winner ratios."""

    SIGNIFICANCE_LEVEL = 0.05

    def analyze(self, employees, winners):
        total = len(employees)
        scores = [e["score"] for e in employees]
        population_mean = sum(scores) / total if total else 0.0
        population_std = statistics.pstdev(scores) if total else 0.0

        winner_count = len(winners)
        winner_mean = None
        z_score = None
        p_value = None
        if winner_count > 0:
            winner_mean = sum(w["score"] for w in winners) / winner_count
            if population_std == 0:
                z_score = 0.0
                p_value = 1.0
            else:
                standard_error = population_std / math.sqrt(winner_count)
                z_score = (winner_mean - population_mean) / standard_error
                p_value = math.erfc(abs(z_score) / math.sqrt(2))

        headcounts = Counter(EmployeeManager.department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(EmployeeManager.department_code(w["employee_id"]) for w in winners)
        departments = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            won = winner_counts.get(code, 0)
            departments.append({
                "code": code,
                "headcount": headcount,
                "expected_ratio": headcount / total if total else 0.0,
                "winner_count": won,
                "winner_ratio": won / winner_count if winner_count else 0.0,
            })

        return {
            "generated_at": datetime.now(),
            "total": total,
            "winner_count": winner_count,
            "population_mean": population_mean,
            "population_std": population_std,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "significance_level": self.SIGNIFICANCE_LEVEL,
            "departments": departments,
        }
