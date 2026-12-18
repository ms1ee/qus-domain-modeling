"""Result presentation, fairness analysis and report generation."""

import math
from datetime import datetime

from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# Colors by prize position: First Prize red, Second Prize blue, Third Prize green.
POSITION_COLORS = ("\033[91m", "\033[94m", "\033[92m")


def _department_of(employee_id):
    return str(employee_id)[:2]


def _format_employee(index, employee):
    dept = _department_of(employee["employee_id"])
    return (
        f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
        f"Dept: {dept} | Points: {employee['score']} | "
        f"Tenure: {employee['tenure']} months"
    )


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    REPORT_DIR = "output"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(members) for name, members in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return

        print("\n========== Draw Results ==========")
        for position, (name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and position < len(POSITION_COLORS):
                color = POSITION_COLORS[position]
            reset = RESET_COLOR if color else ""

            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for index, employee in enumerate(winners, start=1):
                print(f"{color}  {_format_employee(index, employee)}{reset}")
            print()
        print("==================================\n")

    def _unique_winners(self):
        seen = set()
        unique = []
        for members in self._results.values():
            for employee in members:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _fairness_lines(self, employees):
        lines = ["Fairness Report", "-" * 60]
        total = len(employees)
        winners = self._unique_winners()

        if total < 2 or not winners:
            lines.append(
                "Insufficient data for the statistical test "
                "(need at least 2 employees and 1 winner)."
            )
            return lines

        all_scores = [float(employee["score"]) for employee in employees]
        mean_all = sum(all_scores) / total
        variance = sum((x - mean_all) ** 2 for x in all_scores) / (total - 1)
        sd_all = math.sqrt(variance)

        winner_scores = [float(employee["score"]) for employee in winners]
        n_winners = len(winner_scores)
        mean_winners = sum(winner_scores) / n_winners

        lines.append("Participation points (Z-test: winners vs. overall mean):")
        lines.append(f"  Overall population size : {total}")
        lines.append(f"  Overall mean points     : {mean_all:.4f}")
        lines.append(f"  Overall std deviation   : {sd_all:.4f} (sample estimate)")
        lines.append(f"  Number of unique winners: {n_winners}")
        lines.append(f"  Winners' mean points    : {mean_winners:.4f}")

        standard_error = sd_all / math.sqrt(n_winners)
        if standard_error == 0:
            z_stat = 0.0
            p_value = 1.0
        else:
            z_stat = (mean_winners - mean_all) / standard_error
            p_value = math.erfc(abs(z_stat) / math.sqrt(2))

        lines.append(f"  Z statistic             : {z_stat:.4f}")
        lines.append(f"  p-value (two-sided)     : {p_value:.4f}")
        if p_value < self.SIGNIFICANCE_LEVEL:
            conclusion = (
                "Significant difference from the overall mean (p < 0.05)."
            )
        else:
            conclusion = (
                "No significant difference from the overall mean (p >= 0.05)."
            )
        lines.append(f"  Conclusion              : {conclusion}")
        lines.append("")

        lines.append("Department-wise analysis:")
        header = (
            f"  {'Dept':<6}{'Headcount':>10}{'Emp Share %':>13}"
            f"{'Winners':>9}{'Winner Share %':>16}{'Diff (pp)':>11}{'Win Rate %':>12}"
        )
        lines.append(header)

        headcount = {}
        for employee in employees:
            dept = _department_of(employee["employee_id"])
            headcount[dept] = headcount.get(dept, 0) + 1
        winner_count = {}
        for employee in winners:
            dept = _department_of(employee["employee_id"])
            winner_count[dept] = winner_count.get(dept, 0) + 1

        for dept in sorted(headcount):
            count = headcount[dept]
            won = winner_count.get(dept, 0)
            emp_share = count / total * 100
            win_share = won / n_winners * 100
            diff = win_share - emp_share
            win_rate = won / count * 100
            lines.append(
                f"  {dept:<6}{count:>10}{emp_share:>13.2f}{won:>9}"
                f"{win_share:>16.2f}{diff:>+11.2f}{win_rate:>12.2f}"
            )
        lines.append("")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report to the terminal in English."""
        print()
        print("\n".join(self._fairness_lines(employees)))
        print()

    # ------------------------------------------------------------------
    # Report generation and saving
    # ------------------------------------------------------------------
    def generate_report_content(self, employees):
        """Return the full TXT report content (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            "",
            "Draw Results",
            "-" * 60,
        ]

        if not self._results:
            lines.append("No draw results available.")
        else:
            for name, winners in self._results.items():
                lines.append(f"[{name}] ({len(winners)} winner(s))")
                if not winners:
                    lines.append("  (no winners)")
                for index, employee in enumerate(winners, start=1):
                    lines.append("  " + _format_employee(index, employee))
                lines.append("")

        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(self.REPORT_DIR, "lottery_report", "txt")
        return self._file_utils.write_text(path, content)
