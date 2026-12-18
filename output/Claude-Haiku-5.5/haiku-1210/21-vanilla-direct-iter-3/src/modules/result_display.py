"""Result presentation, fairness reporting and TXT export."""

from collections import Counter
from datetime import datetime

from modules.fairness import chi_square_test, z_test_mean
from utils.file_utils import FileUtils

PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
RESET_COLOR = "\033[0m"
ALPHA = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return any(self._results.values())

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if (use_color and index < len(PRIZE_COLORS)) else ""
            for line in self._result_group_lines(name, winners):
                print(self._colorize(line, color))
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.append("=== Draw Results ===")
        if not self._results:
            lines.append("No draw results available.")
        for name, winners in self._results.items():
            lines.extend(self._result_group_lines(name, winners))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content)

    # ---- internal helpers ----

    @staticmethod
    def _colorize(text, color):
        if not color:
            return text
        return f"{color}{text}{RESET_COLOR}"

    @staticmethod
    def _department_of(employee):
        return str(employee["employee_id"])[:2]

    def _result_group_lines(self, name, winners):
        lines = [f"=== {name} ({len(winners)} winner(s)) ==="]
        if not winners:
            lines.append("  No winners.")
            return lines
        lines.append(
            f"  {'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6} {'Points':>8} {'Tenure(m)':>10}"
        )
        for i, e in enumerate(winners, start=1):
            lines.append(
                f"  {i:>4}  {str(e['name']):<12} {str(e['employee_id']):<12} "
                f"{self._department_of(e):<6} {e['score']:>8} {e['tenure']:>10}"
            )
        return lines

    def _unique_winners(self):
        seen = {}
        for winners in self._results.values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())

    @staticmethod
    def _conclusion(p_value):
        return CONSISTENT_TEXT if p_value > ALPHA else INCONSISTENT_TEXT

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available; fairness report cannot be generated.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners were drawn; fairness tests were skipped.")
            return lines

        lines.append(f"Number of unique winners: {len(winners)}")
        lines.append("")

        # 1. Z-test on participation points
        z_result = z_test_mean(
            [w["score"] for w in winners],
            [e["score"] for e in employees],
        )
        lines.append("1. Participation points - Z-test (winners vs. overall)")
        lines.append(f"   Winners' mean points: {z_result['sample_mean']:.4f}")
        lines.append(f"   Overall mean points:  {z_result['population_mean']:.4f}")
        lines.append(f"   z = {z_result['z']:.4f}, p-value = {z_result['p_value']:.4f}")
        lines.append(f"   Conclusion: {self._conclusion(z_result['p_value'])}")
        lines.append("")

        # 2. Chi-square test on department ratios
        total = len(employees)
        dept_headcount = Counter(self._department_of(e) for e in employees)
        dept_winners = Counter(self._department_of(w) for w in winners)
        expected = {d: len(winners) * count / total for d, count in dept_headcount.items()}
        observed = {d: dept_winners.get(d, 0) for d in dept_headcount}
        chi_result = chi_square_test(observed, expected)

        lines.append("2. Department winner ratios - Chi-square test")
        lines.append(
            f"   {'Dept':<8} {'Headcount%':>11} {'Winners':>8} {'Winner%':>9} {'Expected':>10}"
        )
        for dept in sorted(dept_headcount):
            share = dept_headcount[dept] / total * 100
            won = observed[dept]
            won_share = (won / len(winners) * 100) if winners else 0.0
            lines.append(
                f"   {dept:<8} {share:>10.2f}% {won:>8} {won_share:>8.2f}% {expected[dept]:>10.2f}"
            )
        lines.append(
            f"   chi2 = {chi_result['chi2']:.4f}, df = {chi_result['df']}, "
            f"p-value = {chi_result['p_value']:.4f}"
        )
        lines.append(f"   Conclusion: {self._conclusion(chi_result['p_value'])}")
        return lines
