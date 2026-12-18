"""Result presentation, fairness report and TXT export."""

import datetime
import math
import os
import statistics
from collections import Counter

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    REPORT_DIRECTORY = "output"
    COLOR_CODES = {
        1: "\033[31m",  # First Prize: red
        2: "\033[34m",  # Second Prize: blue
        3: "\033[32m",  # Third Prize: green
    }
    COLOR_RESET = "\033[0m"

    def __init__(self):
        self._file_utils = FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------
    # Draw results
    # ------------------------------------------------------------------
    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        for line in self._results_lines(colored=True):
            print(line)

    def _results_lines(self, colored=False):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            color = self.COLOR_CODES.get(position) if colored else None
            header = f"[{prize_name}] ({len(winners)} winner(s))"
            lines.append(self._colorize(header, color))
            if not winners:
                lines.append("  (no winners - draw terminated or not enough candidates)")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {self._department_code(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
                )
                lines.append(self._colorize(row, color))
            lines.append("")
        return lines

    def _colorize(self, text, color):
        if color is None:
            return text
        return f"{color}{text}{self.COLOR_RESET}"

    # ------------------------------------------------------------------
    # Fairness report
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.REPORT_DIRECTORY, f"lottery_report_{timestamp}.txt")
        return self._file_utils.write_text(path, content)

    def _fairness_lines(self, employees):
        data = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        lines.append(f"Unique winners: {data['winner_count']}")
        lines.append(f"Overall mean participation points (all employees): {data['overall_mean']:.4f}")
        if data["winner_count"] == 0:
            lines.append("No winners were drawn; the statistical fairness test is not applicable.")
            return lines

        lines.append(f"Mean participation points of winners: {data['winner_mean']:.4f}")
        lines.append(
            "Z-test (one-sample, population SD): "
            f"z = {data['z']:.4f}, two-sided p-value = {data['p']:.4f}"
        )
        if data["p"] < 0.05:
            lines.append("Interpretation: winners' mean points differ significantly from the overall mean (p < 0.05).")
        else:
            lines.append("Interpretation: no significant difference detected between winners and overall mean (p >= 0.05).")

        lines.append("Department winner ratio vs. department proportion:")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>10}{'Win ratio':>12}")
        for dept in data["departments"]:
            lines.append(
                f"  {dept['code']:<6}{dept['headcount']:>10}"
                f"{dept['proportion'] * 100:>11.2f}%"
                f"{dept['winner_count']:>10}"
                f"{dept['winner_ratio'] * 100:>11.2f}%"
            )
        return lines

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        total = len(employees)
        overall_scores = [employee["score"] for employee in employees]
        overall_mean = sum(overall_scores) / total if total else 0.0

        data = {
            "winner_count": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": None,
            "z": None,
            "p": None,
            "departments": [],
        }
        if not winners or total == 0:
            return data

        n = len(winners)
        winner_mean = sum(winner["score"] for winner in winners) / n
        sigma = statistics.pstdev(overall_scores)
        if sigma > 0:
            z = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
        else:
            z = 0.0
        p_value = math.erfc(abs(z) / math.sqrt(2))

        headcounts = Counter(self._department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(self._department_code(w["employee_id"]) for w in winners)
        departments = []
        for code in sorted(headcounts):
            departments.append({
                "code": code,
                "headcount": headcounts[code],
                "proportion": headcounts[code] / total,
                "winner_count": winner_counts.get(code, 0),
                "winner_ratio": winner_counts.get(code, 0) / n,
            })

        data.update({
            "winner_mean": winner_mean,
            "z": z,
            "p": p_value,
            "departments": departments,
        })
        return data

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    @staticmethod
    def _department_code(employee_id):
        return employee_id[:2]
