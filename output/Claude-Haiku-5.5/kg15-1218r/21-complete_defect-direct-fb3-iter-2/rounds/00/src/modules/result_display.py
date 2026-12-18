"""Result presentation, fairness verification and report export."""

import math
from datetime import datetime

from utils.file_utils import FileUtils
from utils.formatter import format_table


class ResultDisplay:
    """Displays draw results and fairness reports, and saves TXT reports."""

    RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default.
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors for the top three prizes."""
        if not self._results:
            print("No draw results yet.")
            return
        print("\n===== Draw Results =====")
        for index, (name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""
            print(f"{color}--- {name} ({len(winners)} winner(s)) ---{self.RESET}")
            if not winners:
                print("  (no winners)")
                continue
            rows = [
                (
                    position,
                    emp["name"],
                    emp["employee_id"],
                    FileUtils and emp["employee_id"][:2],
                    emp["score"],
                    emp["tenure"],
                )
                for position, emp in enumerate(winners, start=1)
            ]
            table = format_table(
                ["No.", "Name", "Employee ID", "Dept", "Points", "Tenure(months)"], rows
            )
            if color:
                table = "\n".join(f"{color}{line}{self.RESET}" for line in table.splitlines())
            print(table)
        print("========================")

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print()
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results.")
        for index, (name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"[{name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for position, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {emp['name']} | {emp['employee_id']} | "
                    f"Dept {emp['employee_id'][:2]} | Points {emp['score']} | "
                    f"Tenure {emp['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report to the reports directory. Returns the file path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("lottery_report")
        return self._file_utils.write_text_file(path, content)

    def _fairness_lines(self, employees):
        if not employees:
            return ["No employee data available for the fairness report."]

        lines = ["=== Fairness Report ==="]
        population = len(employees)
        pop_mean = sum(emp["score"] for emp in employees) / population
        pop_sd = math.sqrt(
            sum((emp["score"] - pop_mean) ** 2 for emp in employees) / population
        )
        lines.append(f"Population size: {population}")
        lines.append(f"Overall mean participation points: {pop_mean:.4f}")
        lines.append(f"Population std. dev. of points: {pop_sd:.4f}")

        winners = [win for group in self._results.values() for win in group]
        if not winners:
            lines.append("No winners recorded; Z-test and department analysis skipped.")
            return lines

        n = len(winners)
        win_mean = sum(win["score"] for win in winners) / n
        lines.append(f"Winner records: {n}")
        lines.append(f"Winner mean participation points: {win_mean:.4f}")

        if pop_sd == 0:
            z_stat = 0.0
            p_value = 1.0
            lines.append("Population points have zero variance; Z-test is not informative.")
        else:
            z_stat = (win_mean - pop_mean) / (pop_sd / math.sqrt(n))
            p_value = math.erfc(abs(z_stat) / math.sqrt(2))  # two-sided
        lines.append("Test: one-sample Z-test (winner mean vs. overall mean).")
        lines.append(f"Z-statistic: {z_stat:.4f}")
        lines.append(f"P-value (two-sided): {p_value:.4f}")
        if p_value < 0.05:
            lines.append(
                "Conclusion: winners' mean points differ significantly from the overall mean (alpha = 0.05)."
            )
        else:
            lines.append(
                "Conclusion: no significant difference from the overall mean (alpha = 0.05)."
            )

        lines.append("")
        lines.append("Department analysis (winner share vs. headcount share):")
        pop_counts = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            pop_counts[dept] = pop_counts.get(dept, 0) + 1
        win_counts = {}
        for win in winners:
            dept = win["employee_id"][:2]
            win_counts[dept] = win_counts.get(dept, 0) + 1

        rows = []
        for dept in sorted(pop_counts):
            pop_ratio = pop_counts[dept] / population
            win_count = win_counts.get(dept, 0)
            win_ratio = win_count / n
            rows.append(
                (
                    dept,
                    pop_counts[dept],
                    f"{pop_ratio * 100:.2f}%",
                    win_count,
                    f"{win_ratio * 100:.2f}%",
                    f"{(win_ratio - pop_ratio) * 100:+.2f}%",
                )
            )
        lines.append(
            format_table(
                ["Dept", "Headcount", "Headcount %", "Winners", "Winner %", "Difference"],
                rows,
            )
        )
        return lines
