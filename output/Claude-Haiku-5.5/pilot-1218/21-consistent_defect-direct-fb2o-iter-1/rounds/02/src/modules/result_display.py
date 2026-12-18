"""Result presentation, fairness report and TXT export."""

import datetime

from utils.file_utils import FileUtils
from utils.statistics import compute_fairness

RESET = "\033[0m"
PRIZE_COLORS = {
    0: "\033[31m",  # First Prize: red
    1: "\033[34m",  # Second Prize: blue
    2: "\033[32m",  # Third Prize: green
}
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays lottery results and fairness reports, and saves them to files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results) if results else {}

    # ---------------------------------------------------------- result views
    def display_results(self):
        """Print results grouped by prize with colors."""
        for line in self._result_lines(color=True):
            print(line)

    def _result_lines(self, color=False):
        lines = []
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for index, (prize_name, winners) in enumerate(self._results.items()):
            prefix, suffix = "", ""
            if color and index in PRIZE_COLORS:
                prefix, suffix = PRIZE_COLORS[index], RESET
            lines.append(f"{prefix}=== {prize_name} ({len(winners)} winner(s)) ==={suffix}")
            if not winners:
                lines.append("  (no winners)")
            for i, w in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. {w['name']} | ID: {w['employee_id']} | "
                    f"Department: {w['employee_id'][:2]} | Points: {w['score']} | "
                    f"Tenure: {w['tenure']} months"
                )
            lines.append("")
        return lines

    def _flat_winners(self):
        winners = []
        for lst in self._results.values():
            winners.extend(lst)
        return winners

    # -------------------------------------------------------------- fairness
    def _fairness_lines(self, employees):
        winners = self._flat_winners()
        lines = ["===== Fairness Report ====="]
        if not winners:
            lines.append("No winners to analyze.")
            return lines

        stats = compute_fairness(winners, employees)

        lines.append(f"Total winning entries: {stats['winner_count']}")
        lines.append("")
        lines.append("[1] Participation points: Z-test (winners vs. overall)")
        lines.append(f"  Overall mean points:  {stats['overall_mean']:.4f}")
        lines.append(f"  Winners mean points:  {stats['winner_mean']:.4f}")
        lines.append(f"  Z statistic:          {stats['z']:.4f}")
        lines.append(f"  p-value:              {stats['z_p']:.4f}")
        z_ok = stats["z_p"] > SIGNIFICANCE_LEVEL
        lines.append(
            "  Conclusion: " + (
                "Statistically consistent with randomness" if z_ok
                else "Statistically inconsistent with randomness"
            )
        )
        lines.append("")
        lines.append("[2] Department winner ratios: Chi-square test")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Expected':>12}"
        )
        for row in stats["dept_rows"]:
            lines.append(
                f"  {row['department']:<6}{row['headcount']:>10}"
                f"{row['share'] * 100:>9.2f}%{row['winners']:>10}{row['expected']:>12.2f}"
            )
        lines.append(f"  Chi-square (χ²) value: {stats['chi2']:.4f}")
        lines.append(f"  Degrees of freedom:    {stats['df']}")
        lines.append(f"  p-value:               {stats['chi_p']:.4f}")
        chi_ok = stats["chi_p"] > SIGNIFICANCE_LEVEL
        lines.append(
            "  Conclusion: " + (
                "Statistically consistent with randomness" if chi_ok
                else "Statistically inconsistent with randomness"
            )
        )
        lines.append("")
        overall_ok = z_ok and chi_ok
        lines.append(
            "Overall: " + (
                "Statistically consistent with randomness" if overall_ok
                else "Statistically inconsistent with randomness"
            )
        )
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------ file export
    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            "",
            "===== Draw Results =====",
        ]
        lines.extend(self._result_lines(color=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt. Returns the path."""
        now = datetime.datetime.now()
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_timestamp_filename(now)
        return self._file_utils.write_text(filename, content)
