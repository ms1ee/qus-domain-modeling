"""Result presentation, fairness verification and TXT report generation."""

import math
import statistics
from datetime import datetime

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves TXT reports."""

    COLORS = {
        "red": "\033[91m",
        "blue": "\033[94m",
        "green": "\033[92m",
    }
    RESET = "\033[0m"
    POSITION_COLORS = ("red", "blue", "green")
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.results = {}

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return

        for position, (name, winners) in enumerate(self.results.items()):
            color = self._color_for_position(position)
            print(self._colorize(f"=== {name} ({len(winners)} winner(s)) ===", color))
            if not winners:
                print(self._colorize("  No winners drawn.", color))
                continue
            print(self._colorize(self._row_header(), color))
            for index, emp in enumerate(winners, start=1):
                print(self._colorize(self._row(index, emp), color))
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for name, winners in self.results.items():
            lines.append("")
            lines.append(f"{name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners drawn.")
                continue
            lines.append("  " + self._row_header())
            for index, emp in enumerate(winners, start=1):
                lines.append("  " + self._row(index, emp))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path("lottery_report")
        return self.file_utils.write_text_file(path, content)

    # ----- internal helpers -----

    def _fairness_lines(self, employees):
        stats = self._compute_fairness(employees)
        lines = ["=== Fairness Report ===",
                 f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"]
        if stats is None:
            lines.append("No winners were drawn, fairness analysis is not available.")
            return lines

        lines.extend([
            f"Number of unique winners: {stats['winner_count']}",
            f"Mean participation points of winners: {stats['winner_mean']:.4f}",
            f"Overall mean participation points: {stats['overall_mean']:.4f}",
            f"Z-score: {stats['z_score']:.4f}",
            f"P-value (two-sided): {stats['p_value']:.4f}",
        ])
        if stats["p_value"] < self.SIGNIFICANCE_LEVEL:
            lines.append("Conclusion: winners' mean points differ significantly from the overall mean (p < 0.05).")
        else:
            lines.append("Conclusion: no significant difference between winners' mean points and the overall mean (p >= 0.05).")

        lines.append("")
        lines.append("Department winner ratios vs. department proportions:")
        lines.append(f"  {'Dept':<8}{'Headcount':<12}{'Proportion':<14}{'Winners':<10}{'Winner Ratio'}")
        for row in stats["departments"]:
            lines.append(
                f"  {row['code']:<8}{row['headcount']:<12}"
                f"{row['proportion'] * 100:>12.2f}%  {row['winners']:<10}"
                f"{row['winner_ratio'] * 100:>10.2f}%"
            )
        return lines

    def _compute_fairness(self, employees):
        if not employees:
            raise ValueError("员工名单为空，无法生成公平性报告")

        winners = self._unique_winners()
        if not winners:
            return None

        all_scores = [float(emp["score"]) for emp in employees]
        overall_mean = statistics.fmean(all_scores)
        sigma = statistics.pstdev(all_scores)

        winner_scores = [float(emp["score"]) for emp in winners]
        winner_mean = statistics.fmean(winner_scores)
        n = len(winners)

        if sigma == 0:
            z_score = 0.0
        else:
            z_score = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
        p_value = math.erfc(abs(z_score) / math.sqrt(2))

        total_by_dept = {}
        for emp in employees:
            code = emp["employee_id"][:2]
            total_by_dept[code] = total_by_dept.get(code, 0) + 1

        winners_by_dept = {}
        for emp in winners:
            code = emp["employee_id"][:2]
            winners_by_dept[code] = winners_by_dept.get(code, 0) + 1

        departments = []
        total_people = len(employees)
        for code in sorted(total_by_dept):
            headcount = total_by_dept[code]
            win_count = winners_by_dept.get(code, 0)
            departments.append({
                "code": code,
                "headcount": headcount,
                "proportion": headcount / total_people,
                "winners": win_count,
                "winner_ratio": win_count / n,
            })

        return {
            "winner_count": n,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "z_score": z_score,
            "p_value": p_value,
            "departments": departments,
        }

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _color_for_position(self, position):
        if position < len(self.POSITION_COLORS):
            return self.POSITION_COLORS[position]
        return "default"

    def _colorize(self, text, color):
        code = self.COLORS.get(color)
        if not code:
            return text
        return f"{code}{text}{self.RESET}"

    @staticmethod
    def _row_header():
        return f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':<10}Tenure(months)"

    @staticmethod
    def _row(index, emp):
        dept = emp["employee_id"][:2]
        return (
            f"{index:<6}{emp['name']:<14}{emp['employee_id']:<14}"
            f"{dept:<8}{emp['score']:<10}{emp['tenure']}"
        )
