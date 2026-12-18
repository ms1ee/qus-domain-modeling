"""Result presentation, fairness report and TXT export."""

import math
import statistics
from collections import Counter
from datetime import datetime

from utils.console import BLUE, GREEN, RED, colorize
from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, two_tailed_p_from_z

PRIZE_COLORS = (RED, BLUE, GREEN)
ALPHA = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (possible bias)"


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        print("\n".join(self._result_lines(colored=True)))

    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else None
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            lines.append(colorize(header, color))
            if not winners:
                lines.append("  No winners (draw terminated or no eligible candidates).")
            for number, employee in enumerate(winners, 1):
                row = (f"  {number}. Name: {employee['name']} | ID: {employee['employee_id']} | "
                       f"Dept: {employee['employee_id'][:2]} | Points: {employee['score']} | "
                       f"Tenure: {employee['tenure']} months")
                lines.append(colorize(row, color))
            lines.append("")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines += self._result_lines(colored=False)
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to a timestamped TXT file.

        Returns the absolute path of the saved file.
        """
        content = self.generate_report_content(employees)
        path = self._file_utils.default_output_path()
        return self._file_utils.write_text(path, content)

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    @staticmethod
    def _verdict(p_value):
        return CONSISTENT_TEXT if p_value > ALPHA else INCONSISTENT_TEXT

    def _fairness_lines(self, employees):
        winners = self._all_winners()
        lines = ["=== Fairness Report ===",
                 f"Total employees: {len(employees)}",
                 f"Total winner entries: {len(winners)}"]
        if not employees or not winners:
            lines.append("Insufficient data to compute the fairness report.")
            return lines

        # Z-test: mean participation points of winners vs overall mean.
        all_scores = [e["score"] for e in employees]
        overall_mean = statistics.fmean(all_scores)
        sigma = statistics.pstdev(all_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = statistics.fmean(winner_scores)
        if sigma == 0:
            z_value = 0.0
        else:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(len(winner_scores)))
        p_z = two_tailed_p_from_z(z_value)
        lines += [
            "",
            "-- Participation points (Z-test) --",
            f"Overall mean points: {overall_mean:.4f}",
            f"Winners mean points: {winner_mean:.4f}",
            f"Z = {z_value:.4f}",
            f"p-value = {p_z:.4f}",
            f"Conclusion: {self._verdict(p_z)}",
        ]

        # Chi-square: department winner distribution vs department proportions.
        total_employees = len(employees)
        total_winners = len(winners)
        dept_totals = Counter(e["employee_id"][:2] for e in employees)
        dept_wins = Counter(w["employee_id"][:2] for w in winners)
        departments = sorted(dept_totals)
        chi2 = 0.0
        lines += [
            "",
            "-- Department winner ratios (Chi-square test) --",
            "Dept | Proportion | Winner ratio | Expected | Observed",
        ]
        for dept in departments:
            proportion = dept_totals[dept] / total_employees
            expected = total_winners * proportion
            observed = dept_wins.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            winner_ratio = observed / total_winners
            lines.append(f"{dept} | {proportion * 100:.2f}% | {winner_ratio * 100:.2f}% | "
                         f"{expected:.2f} | {observed}")
        df = len(departments) - 1
        if df < 1:
            p_chi = 1.0
            lines.append("Only one department present; chi-square test is not applicable.")
        else:
            p_chi = chi_square_sf(chi2, df)
        lines += [
            f"Chi-square = {chi2:.4f} (df = {df})",
            f"p-value = {p_chi:.4f}",
            f"Conclusion: {self._verdict(p_chi)}",
        ]
        return lines
