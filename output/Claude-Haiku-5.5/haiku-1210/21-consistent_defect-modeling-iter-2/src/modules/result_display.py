"""Result presentation, fairness analysis and TXT export."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import mean, population_std, z_test_mean, chi_square_sf


ANSI_RESET = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
# Colors are assigned by prize rank: First, Second, Third; others use default.
PRIZE_RANK_COLORS = ["red", "blue", "green"]
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (dict of prize name -> list of winners)."""
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with per-prize terminal colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_RANK_COLORS[index] if index < len(PRIZE_RANK_COLORS) else None
            prefix = ANSI_COLORS.get(color, "") if color else ""
            suffix = ANSI_RESET if color else ""
            print(f"{prefix}=== {prize_name} ({len(winners)} winner(s)) ==={suffix}")
            if not winners:
                print("  No winners drawn for this prize.")
            for position, winner in enumerate(winners, start=1):
                line = self._format_winner_line(position, winner)
                print(f"{prefix}{line}{suffix}")
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results and fairness report)."""
        lines = [
            "LOTTERY RESULTS",
            "Cheng Qingdao District 1 Lottery System",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 72,
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append("")
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners drawn for this prize.")
            for position, winner in enumerate(winners, start=1):
                lines.append(self._format_winner_line(position, winner))
        lines.append("")
        lines.append("=" * 72)
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        file_name = self._file_utils.build_result_file_name()
        path = os.path.join(os.getcwd(), file_name)
        return self._file_utils.write_text(path, content)

    # ----- internal helpers -------------------------------------------------

    @staticmethod
    def _department_of(employee_id):
        return employee_id[:2]

    def _format_winner_line(self, position, winner):
        dept = self._department_of(winner["employee_id"])
        return (
            f"  {position:>3}. {winner['name']:<16} ID: {winner['employee_id']:<12} "
            f"Dept: {dept:<4} Points: {winner['score']:<8} "
            f"Tenure(months): {winner['tenure']}"
        )

    def _all_winners(self):
        winners = []
        for winner_list in self._results.values():
            winners.extend(winner_list)
        return winners

    def _fairness_lines(self, employees):
        lines = ["FAIRNESS REPORT", "-" * 72]
        lines.append(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")

        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines

        winners = self._all_winners()
        population_scores = [e["score"] for e in employees]
        pop_mean = mean(population_scores)
        pop_std = population_std(population_scores)
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winning draws: {len(winners)}")

        if not winners:
            lines.append("No winners available for analysis.")
            return lines

        # Test 1: Z-test on participation points.
        winner_scores = [w["score"] for w in winners]
        winner_mean = mean(winner_scores)
        z_stat, p_z = z_test_mean(winner_mean, pop_mean, pop_std, len(winner_scores))
        lines.append("")
        lines.append("[Test 1] Z-test: participation points of winners vs. overall mean")
        lines.append(f"  Overall mean points : {pop_mean:.4f}")
        lines.append(f"  Winners' mean points: {winner_mean:.4f} (n = {len(winner_scores)})")
        lines.append(f"  Z statistic         : {z_stat:.4f}")
        lines.append(f"  p-value             : {p_z:.4f}")

        # Test 2: Chi-square test on department win shares.
        headcount = Counter(self._department_of(e["employee_id"]) for e in employees)
        wins = Counter(self._department_of(w["employee_id"]) for w in winners)
        total_people = len(employees)
        total_wins = len(winners)

        chi2 = 0.0
        lines.append("")
        lines.append("[Test 2] Chi-square test: department winner ratio vs. department proportion")
        lines.append(
            f"  {'Dept':<8}{'Headcount':>10}{'Dept Share':>12}"
            f"{'Wins':>8}{'Win Share':>12}{'Expected':>12}"
        )
        for dept in sorted(headcount):
            observed = wins.get(dept, 0)
            expected = total_wins * headcount[dept] / total_people
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            dept_share = headcount[dept] / total_people
            win_share = observed / total_wins
            lines.append(
                f"  {dept:<8}{headcount[dept]:>10}{dept_share:>12.2%}"
                f"{observed:>8}{win_share:>12.2%}{expected:>12.2f}"
            )

        df = len(headcount) - 1
        if df > 0:
            p_chi = chi_square_sf(chi2, df)
            lines.append(f"  Chi-square statistic (χ²): {chi2:.4f}")
            lines.append(f"  Degrees of freedom       : {df}")
            lines.append(f"  p-value                  : {p_chi:.4f}")
        else:
            p_chi = 1.0
            lines.append("  Only one department present; chi-square test not applicable.")

        # Conclusion.
        consistent = p_z > SIGNIFICANCE_LEVEL and p_chi > SIGNIFICANCE_LEVEL
        lines.append("")
        lines.append("CONCLUSION")
        if consistent:
            lines.append("Statistically consistent with randomness")
        else:
            lines.append(
                "Not statistically consistent with randomness "
                "(at least one p-value <= 0.05)"
            )
        return lines
