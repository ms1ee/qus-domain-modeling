"""Result presentation, fairness report and TXT export."""

import os
from collections import Counter
from datetime import datetime
from typing import Dict, List

from utils.file_utils import FileUtils
from utils.stats_utils import ALPHA, chi_square_goodness_of_fit, conclusion_for, z_test_mean

PRIZE_COLORS = [
    "\033[31m",  # First prize: red
    "\033[34m",  # Second prize: blue
    "\033[32m",  # Third prize: green
]
COLOR_RESET = "\033[0m"


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self.results: Dict[str, List[Dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self.results = dict(results) if results else {}

    def has_results(self) -> bool:
        return bool(self.results)

    # ---------------------------------------------------------- result display
    def display_results(self) -> None:
        """Print winners grouped by prize. Colors: 1st red, 2nd blue, 3rd green, others default."""
        if not self.results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            reset = COLOR_RESET if color else ""
            print(f"\n{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners (draw terminated: not enough candidates).{reset}")
                continue
            for idx, emp in enumerate(winners, start=1):
                print(
                    f"{color}{idx:>3}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )

    # --------------------------------------------------------- fairness report
    def _all_winners(self) -> List[Dict]:
        winners: List[Dict] = []
        for prize_winners in self.results.values():
            winners.extend(prize_winners)
        return winners

    def _fairness_lines(self, employees: List[Dict]) -> List[str]:
        lines = ["=== Fairness Report ==="]
        winners = self._all_winners()
        if not employees or not winners:
            lines.append("No winners to evaluate; fairness report skipped.")
            return lines

        # Z-test on participation points
        sample_scores = [w["score"] for w in winners]
        population_scores = [e["score"] for e in employees]
        sample_mean, pop_mean, z, p_z = z_test_mean(sample_scores, population_scores)
        lines.append("")
        lines.append("[Z-test: participation points of winners vs. overall mean]")
        lines.append(f"  Winners' mean points: {sample_mean:.4f}")
        lines.append(f"  Overall mean points:  {pop_mean:.4f}")
        lines.append(f"  z = {z:.4f}, p-value = {p_z:.4f}")
        lines.append(f"  Conclusion: {conclusion_for(p_z)}")

        # Chi-square test on department distribution
        dept_counts = Counter(e["employee_id"][:2] for e in employees)
        total = len(employees)
        proportions = {dept: count / total for dept, count in sorted(dept_counts.items())}
        observed = Counter(w["employee_id"][:2] for w in winners)
        chi2, df, p_chi, _ = chi_square_goodness_of_fit(dict(observed), proportions)
        lines.append("")
        lines.append("[Chi-square test: department ratio of winners vs. department proportions]")
        for dept, proportion in proportions.items():
            win_count = observed.get(dept, 0)
            win_ratio = win_count / len(winners) * 100
            lines.append(
                f"  Dept {dept}: winners {win_count} ({win_ratio:.2f}%) vs. "
                f"headcount share {proportion * 100:.2f}%"
            )
        lines.append(f"  χ² = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
        lines.append(f"  Conclusion: {conclusion_for(p_chi)}")

        lines.append("")
        overall_ok = p_z > ALPHA and p_chi > ALPHA
        if overall_ok:
            lines.append("Overall: Statistically consistent with randomness")
        else:
            lines.append("Overall: Statistically inconsistent with randomness (deviation detected)")
        return lines

    def display_fairness_report(self, employees: List[Dict]) -> None:
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    # --------------------------------------------------------------- export
    def generate_report_content(self, employees: List[Dict]) -> str:
        """Return the text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total participants: {len(employees)}",
            "",
            "=== Draw Results ===",
        ]
        for prize_name, winners in self.results.items():
            lines.append(f"[{prize_name}] winners: {len(winners)}")
            if not winners:
                lines.append("  No winners (draw terminated: not enough candidates).")
            for idx, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[Dict]) -> str:
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt in the current directory."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename()
        path = os.path.join(os.getcwd(), filename)
        self._file_utils.write_text_file(path, content)
        return path
