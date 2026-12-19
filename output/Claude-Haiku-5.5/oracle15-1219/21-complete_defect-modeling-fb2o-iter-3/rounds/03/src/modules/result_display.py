"""Result presentation, fairness report and TXT report saving."""

from datetime import datetime

from modules.employee_list import department_of
from modules.fairness import SIGNIFICANCE_LEVEL, FairnessAnalyzer
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
REPORT_PREFIX = "lottery_results"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self, output_dir="output", use_color=True):
        self._results = {}
        self._output_dir = output_dir
        self._use_color = use_color
        self._file_utils = FileUtils()
        self._analyzer = FairnessAnalyzer()

    def set_results(self, results):
        """Store draw results: {prize name: [employee, ...]} in prize order."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        if not self._results:
            print("No draw results available.")
            return
        print(self._build_results_section(color=self._use_color))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._build_fairness_section(employees))

    def generate_report_content(self, employees) -> str:
        """Return the plain-text content (no color codes) of the TXT report."""
        sections = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            self._build_results_section(color=False),
            "",
            self._build_fairness_section(employees),
            "",
        ]
        return "\n".join(sections)

    def save_report(self, employees) -> str:
        """Save the TXT report as lottery_results_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.generate_timestamped_path(self._output_dir,
                                                          REPORT_PREFIX)
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------- sections
    def _build_results_section(self, color=False) -> str:
        if not self._results:
            return "No draw results available."
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            group = [f"[{prize_name}] ({len(winners)} winner(s))"]
            if not winners:
                group.append("  (no winners)")
            else:
                group.append("  No. | Name | Employee ID | Department | Points | Tenure (months)")
                for rank, winner in enumerate(winners, start=1):
                    group.append(
                        f"  {rank:>3} | {winner['name']} | {winner['employee_id']} | "
                        f"{department_of(winner['employee_id'])} | {winner['score']} | "
                        f"{winner['tenure']}"
                    )
            if color:
                group = [self._colorize(line, position) for line in group]
            lines.extend(group)
            lines.append("")
        return "\n".join(lines).rstrip()

    def _build_fairness_section(self, employees) -> str:
        lines = ["=== Fairness Report ===",
                 f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"]
        if not employees:
            lines.append("No employee data available.")
            return "\n".join(lines)

        winner_ids = self._winner_ids()
        winners = [employee for employee in employees
                   if employee["employee_id"] in winner_ids]
        analysis = self._analyzer.analyze(employees, winners)

        lines.append(f"Total participants: {len(employees)}")
        lines.append(f"Unique winners: {len(winners)}")
        lines.append("")
        lines.append("-- Z-test: participation points, winners vs overall --")
        lines.append(f"Overall mean points: {analysis['overall_mean']:.2f}")
        if analysis["winner_mean"] is None:
            lines.append("Winner mean points: N/A (no winners)")
        else:
            lines.append(f"Winner mean points: {analysis['winner_mean']:.2f}")
        z_score = analysis["z_score"]
        p_value = analysis["p_value"]
        if z_score is None:
            lines.append("Z-test: not applicable (requires at least one winner "
                         "and non-constant participation points)")
        else:
            verdict = ("significant difference" if p_value < SIGNIFICANCE_LEVEL
                       else "no significant difference")
            lines.append(f"Z-score: {z_score:.4f}")
            lines.append(f"p-value (two-sided): {p_value:.4f}")
            lines.append(f"Conclusion (alpha={SIGNIFICANCE_LEVEL}): {verdict}")
        lines.append("")
        lines.append("-- Department winner ratios vs department proportions --")
        lines.append("Dept | Headcount | Population ratio | Winners | Winner ratio | Difference")
        for row in analysis["departments"]:
            population_pct = row["population_ratio"] * 100
            winner_pct = row["winner_ratio"] * 100
            lines.append(
                f"{row['code']:<4} | {row['headcount']:>9} | {population_pct:>15.2f}% | "
                f"{row['winners']:>7} | {winner_pct:>11.2f}% | "
                f"{winner_pct - population_pct:+.2f}%"
            )
        lines.append("")
        lines.append("-- Chi-squared goodness-of-fit test: department winners vs expected --")
        chi_square = analysis["chi_square"]
        if chi_square is None:
            lines.append("Chi-squared test: not applicable (requires winners and at least "
                         "two departments)")
        else:
            chi_p = analysis["chi_p_value"]
            chi_verdict = ("significant difference" if chi_p < SIGNIFICANCE_LEVEL
                           else "no significant difference")
            lines.append(f"Chi-squared statistic: {chi_square:.4f}")
            lines.append(f"Degrees of freedom: {analysis['chi_df']}")
            lines.append(f"p-value: {chi_p:.4f}")
            lines.append(f"Conclusion (alpha={SIGNIFICANCE_LEVEL}): {chi_verdict}")
        lines.append("")
        lines.append("-- Randomness automatic marking --")
        lines.append(f"Randomness verdict: {analysis['verdict']}")
        return "\n".join(lines)

    # -------------------------------------------------------------- helpers
    def _winner_ids(self) -> set:
        return {winner["employee_id"]
                for winners in self._results.values()
                for winner in winners}

    @staticmethod
    def _colorize(text, position) -> str:
        if position < len(PRIZE_COLORS):
            return f"{PRIZE_COLORS[position]}{text}{RESET_COLOR}"
        return text
