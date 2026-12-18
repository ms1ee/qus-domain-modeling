"""Result presentation: colored draw results, fairness report, and TXT export."""

import os
from datetime import datetime

from modules.fairness_analyzer import ALPHA, FairnessAnalyzer
from utils.file_utils import FileUtils, get_department


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    # Colors are assigned by draw position: 1st prize red, 2nd blue, 3rd green, others default.
    PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")
    RESET = "\033[0m"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._analyzer = FairnessAnalyzer()
        if os.name == "nt":
            os.system("")  # enable ANSI escape sequences on Windows terminals

    def set_results(self, results):
        """Store draw results (dict: prize name -> list of employees), keeping prize order."""
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        if not self._results:
            print("No draw results to display.")
            return
        print(self.generate_results_text(colored=True))

    def generate_results_text(self, colored=False):
        """Return the grouped draw results as text, optionally with ANSI colors."""
        if not self._results:
            return "No draw results available."
        lines = ["Draw Results", "=" * 60]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if colored and position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position]
            reset = self.RESET if color else ""

            lines.append(f"{color}[{prize_name}] - {len(winners)} winner(s){reset}")
            if not winners:
                lines.append(f"{color}  No winners (draw not completed or no eligible candidates)"
                             f"{reset}")
            for index, emp in enumerate(winners, start=1):
                line = (f"  {index:>2}. {emp['name']} | ID: {emp['employee_id']} | "
                        f"Dept: {get_department(emp['employee_id'])} | "
                        f"Points: {emp['score']} | Tenure: {emp['tenure']} months")
                lines.append(f"{color}{line}{reset}")
            lines.append("")
        return "\n".join(lines).rstrip()

    def _unique_winners(self):
        """Return winners across all prizes, de-duplicated by employee ID, in draw order."""
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    @staticmethod
    def _verdict(p_value):
        if p_value is None:
            return "N/A"
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def generate_fairness_text(self, employees):
        """Return the fairness report text (English)."""
        if not employees:
            return "Fairness Report\n" + "=" * 60 + "\nNo employee data available."

        winners = self._unique_winners()
        analysis = self._analyzer.analyze(employees, winners)

        out = [
            "Fairness Report",
            "=" * 60,
            f"Total employees      : {len(employees)}",
            f"Unique winners       : {len(winners)}",
            f"Overall mean points  : {analysis['overall_mean']:.2f}",
            "",
            "1. Participation points - Z-test (winners vs. overall mean)",
        ]
        if analysis["z_score"] is None:
            out.append("   Not applicable: no winners or zero variance in participation points.")
        else:
            out.append(f"   Winners' mean points : {analysis['winner_mean']:.2f}")
            out.append(f"   Z statistic          : {analysis['z_score']:.4f}")
            out.append(f"   p-value (two-sided)  : {analysis['z_p_value']:.4g}")
            out.append(f"   Result               : {self._verdict(analysis['z_p_value'])}")
        out.append("")

        out.append("2. Department distribution - Chi-square test")
        if analysis["chi2"] is None:
            out.append("   Not applicable: no winners or only one department.")
        else:
            out.append(f"   {'Dept':<8}{'Headcount':>10}{'Share':>9}{'Winners':>9}{'Expected':>10}")
            for row in analysis["departments"]:
                out.append(
                    f"   {row['dept']:<8}{row['headcount']:>10}{row['share'] * 100:>8.1f}%"
                    f"{row['winners']:>9}{row['expected']:>10.2f}"
                )
            out.append(f"   Chi-square (X^2)     : {analysis['chi2']:.4f}")
            out.append(f"   Degrees of freedom   : {analysis['df']}")
            out.append(f"   p-value              : {analysis['chi2_p_value']:.4g}")
            out.append(f"   Result               : {self._verdict(analysis['chi2_p_value'])}")
        out.append("")

        overall = analysis["overall_consistent"]
        if overall is None:
            out.append("Overall: not determined (no applicable test).")
        elif overall:
            out.append("Overall: Statistically consistent with randomness")
        else:
            out.append("Overall: Statistically inconsistent with randomness (p <= 0.05)")
        return "\n".join(out)

    def display_fairness_report(self, employees):
        """Print the fairness report."""
        print(self.generate_fairness_text(employees))

    def generate_report_content(self, employees):
        """Return the full TXT report content (draw results and fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "",
            self.generate_results_text(colored=False),
            "",
            self.generate_fairness_text(employees),
            "",
        ]
        return "\n".join(lines)

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt in the current directory. Returns the path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_report_filename()
        path = os.path.join(os.getcwd(), filename)
        return self._file_utils.write_text(path, content)
