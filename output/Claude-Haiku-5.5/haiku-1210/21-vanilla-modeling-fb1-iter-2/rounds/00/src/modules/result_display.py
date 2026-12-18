"""Result presentation, fairness report rendering and TXT export."""

import os
from datetime import datetime

from modules.fairness_analyzer import SIGNIFICANCE_LEVEL, build_fairness_analysis
from utils.file_utils import FileUtils

PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # First: red, Second: blue, Third: green
RESET_COLOR = "\033[0m"

if os.name == "nt":
    os.system("")  # enable ANSI escape sequences on Windows terminals


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (dict: prize name -> list of winners), in prize order."""
        self.results = dict(results or {})

    def display_results(self):
        """Print the winners grouped by prize with colors."""
        print(self.format_results(colored=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._fairness_text(employees))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sections = [
            "=" * 60,
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {generated}",
            "=" * 60,
            "",
            "DRAW RESULTS",
            "-" * 60,
            self.format_results(colored=False),
            "",
            self._fairness_text(employees),
            "",
        ]
        return "\n".join(sections)

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path(directory=os.getcwd())
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------ formatting
    def format_results(self, colored=False):
        if not self.results:
            return "No draw results available."
        lines = []
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if colored and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners drawn for this prize.{reset}")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {winner['employee_id'][:2]} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _fairness_text(self, employees):
        winners = self._unique_winners()
        analysis = build_fairness_analysis(winners, employees or [])
        lines = [
            "=" * 60,
            "FAIRNESS REPORT",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 60,
        ]
        if analysis is None:
            lines.append("No employee data available; fairness analysis cannot be performed.")
            return "\n".join(lines)

        lines.append(f"Population size: {analysis['population_size']}")
        lines.append(f"Unique winners: {analysis['winner_count']}")
        if analysis["winner_count"] == 0:
            lines.append("No winners drawn; fairness tests are not applicable.")
            lines.append("Conclusion: Not evaluated")
            return "\n".join(lines)

        z_test = analysis["z_test"]
        lines.append("")
        lines.append("[1] Z-test: mean participation points of winners vs overall mean")
        if z_test:
            lines.append(f"    Winner mean points : {z_test['sample_mean']:.4f}")
            lines.append(f"    Overall mean points: {z_test['population_mean']:.4f}")
            lines.append(f"    Z statistic        : {z_test['statistic']:.4f}")
            lines.append(f"    p-value            : {z_test['p_value']:.6f}")
        else:
            lines.append("    Not applicable.")

        chi = analysis["chi_square"]
        lines.append("")
        lines.append("[2] Chi-square test: department winner ratios vs department proportions")
        if chi:
            lines.append(f"    chi² statistic     : {chi['statistic']:.4f}")
            lines.append(f"    Degrees of freedom : {chi['degrees_of_freedom']}")
            lines.append(f"    p-value            : {chi['p_value']:.6f}")
        else:
            lines.append("    Not applicable.")
        lines.append("")
        lines.append(f"    {'Dept':<8}{'Headcount':>10}{'Dept %':>10}"
                     f"{'Winners':>10}{'Winner %':>10}")
        for dept in analysis["departments"]:
            lines.append(
                f"    {dept['code']:<8}{dept['headcount']:>10}"
                f"{dept['headcount_ratio'] * 100:>9.2f}%"
                f"{dept['winners']:>10}"
                f"{dept['winner_ratio'] * 100:>9.2f}%"
            )
        lines.append("")
        if analysis["consistent"]:
            conclusion = "Statistically consistent with randomness"
        else:
            conclusion = (f"Not statistically consistent with randomness "
                          f"(a p-value <= {SIGNIFICANCE_LEVEL} was found)")
        lines.append(f"Conclusion: {conclusion}")
        return "\n".join(lines)
