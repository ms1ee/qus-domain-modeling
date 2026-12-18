"""Result presentation, fairness reporting and TXT export."""

import os
from datetime import datetime

from modules.statistics import SIGNIFICANCE_LEVEL, compute_fairness
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# Position in the result order -> terminal color. Others use the default color.
PRIZE_COLORS = {
    0: "\033[31m",  # First Prize: red
    1: "\033[34m",  # Second Prize: blue
    2: "\033[32m",  # Third Prize: green
}


class ResultDisplay:
    """Displays draw results, fairness reports and saves them to TXT files."""

    def __init__(self):
        self.results: dict[str, list[dict]] = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(group) for name, group in results.items()}

    # ------------------------------------------------------------- formatting
    @staticmethod
    def _format_line(index: int, emp: dict) -> str:
        return (f"{index}. {emp['name']} | ID: {emp['employee_id']} | "
                f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                f"Tenure: {emp['tenure']} months")

    def _plain_result_lines(self) -> list[str]:
        if not self.results:
            return ["No draw results available."]
        lines = []
        for name, group in self.results.items():
            lines.append(f"=== {name} ({len(group)} winner(s)) ===")
            if not group:
                lines.append("  No winners (draw terminated).")
            for idx, emp in enumerate(group, start=1):
                lines.append("  " + self._format_line(idx, emp))
            lines.append("")
        return lines

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]
        stats = compute_fairness(employees, self.results)
        if stats is None:
            lines.append("No winners or employee data available for fairness analysis.")
            return lines

        lines.append(f"Total employees: {stats['population_size']}")
        lines.append(f"Total winner entries: {stats['winner_count']}")
        lines.append("")
        lines.append("1) Participation points: Z-test (prize winners vs. overall mean)")
        lines.append(f"   Overall mean points: {stats['population_mean']:.4f}")
        lines.append(f"   Winners' mean points: {stats['winner_mean']:.4f}")
        lines.append(f"   Z-score: {stats['z_score']:.4f}")
        lines.append(f"   p-value (two-tailed): {stats['z_p_value']:.4f}")
        lines.append("")
        lines.append("2) Department distribution: Chi-square test")
        lines.append("   Dept | Headcount | Headcount % | Winners | Winner %")
        for row in stats["department_rows"]:
            lines.append(
                f"   {row['department']:>4} | {row['headcount']:>9} | "
                f"{row['headcount_ratio'] * 100:>10.2f}% | {row['winners']:>7} | "
                f"{row['winner_ratio'] * 100:>7.2f}%"
            )
        lines.append(f"   Chi-square value (χ²): {stats['chi_square']:.4f}")
        lines.append(f"   Degrees of freedom: {stats['degrees_of_freedom']}")
        lines.append(f"   p-value: {stats['chi_p_value']:.4f}")
        lines.append("")
        if stats["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append(f"Conclusion: Not statistically consistent with randomness "
                         f"(p <= {SIGNIFICANCE_LEVEL})")
        return lines

    # ---------------------------------------------------------------- display
    def display_results(self):
        """Print results grouped by prize with colors per prize rank."""
        if not self.results:
            print("No draw results available.")
            return
        for position, (name, group) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(position, "")
            reset = ANSI_RESET if color else ""
            print(f"{color}=== {name} ({len(group)} winner(s)) ==={reset}")
            if not group:
                print("  No winners (draw terminated).")
            for idx, emp in enumerate(group, start=1):
                print(f"{color}  {self._format_line(idx, emp)}{reset}")
            print()

    def display_fairness_report(self, employees: list[dict]):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ----------------------------------------------------------------- export
    def generate_report_content(self, employees: list[dict]) -> str:
        """Plain-text content of the TXT result file (no color codes)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._plain_result_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        """Save results and fairness report to a TXT file; returns its absolute path."""
        now = datetime.now()
        filename = self.file_utils.build_result_filename(now)
        path = os.path.join(os.getcwd(), filename)
        content = self.generate_report_content(employees)
        self.file_utils.write_text(path, content)
        return path
