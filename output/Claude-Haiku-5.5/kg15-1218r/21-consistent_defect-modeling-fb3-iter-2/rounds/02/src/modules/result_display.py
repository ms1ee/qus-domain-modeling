"""Result presentation, fairness analysis and TXT export."""

import os
import sys
from datetime import datetime

from modules.employee_list import department_code
from utils.file_utils import FileUtils
from utils.stats import z_test_mean, chi_square_test, chi_square_sf


SIGNIFICANCE_LEVEL = 0.05
PRIZE_COLOR_CODES = ("31", "34", "32")  # red, blue, green; others default
RESET_CODE = "\033[0m"
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self.output_directory = None  # defaults to the current working directory

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def display_results(self, use_color=None):
        """Print winners grouped by prize, colored per prize rank."""
        if use_color is None:
            use_color = sys.stdout.isatty()
        print("\n".join(self._render_results(use_color)))

    def _render_results(self, use_color):
        if not self._results:
            return ["No draw results available."]

        lines = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            lines.append(self._colorize(f"=== {prize_name} ({len(winners)} winner(s)) ===", index, use_color))
            if not winners:
                lines.append("  (no winners - draw terminated or no candidates)")
                lines.append("")
                continue
            header = (
                f"{'No.':<5}{'Name':<16}{'Employee ID':<16}{'Dept':<8}"
                f"{'Points':<10}{'Tenure(months)'}"
            )
            lines.append(header)
            for position, winner in enumerate(winners, start=1):
                row = (
                    f"{position:<5}{winner['name']:<16}{winner['employee_id']:<16}"
                    f"{department_code(winner['employee_id']):<8}"
                    f"{winner['score']:<10}{winner['tenure']}"
                )
                lines.append(self._colorize(row, index, use_color))
            lines.append("")
        return lines

    @staticmethod
    def _colorize(text, prize_index, use_color):
        if not use_color or prize_index >= len(PRIZE_COLOR_CODES):
            return text
        return f"\033[{PRIZE_COLOR_CODES[prize_index]}m{text}{RESET_CODE}"

    # ------------------------------------------------------------------ #
    # Fairness
    # ------------------------------------------------------------------ #
    def compute_fairness(self, employees):
        """Compute fairness statistics for the current draw results."""
        winners = [winner for group in self._results.values() for winner in group]
        total = len(employees)
        headcount = {}
        for employee in employees:
            code = department_code(employee["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1

        metrics = {
            "generated_at": datetime.now(),
            "has_winners": bool(winners),
            "winner_count": len(winners),
            "headcount": headcount,
            "total": total,
        }
        if not winners or total == 0:
            metrics.update(
                {
                    "mean_winners": 0.0,
                    "mean_overall": 0.0,
                    "z": 0.0,
                    "z_p": 1.0,
                    "chi2": 0.0,
                    "chi2_p": 1.0,
                    "df": 0,
                    "observed": {},
                    "expected": {},
                    "conclusion": "N/A (no winners drawn)",
                }
            )
            return metrics

        overall_points = [employee["score"] for employee in employees]
        winner_points = [winner["score"] for winner in winners]
        mean_winners, mean_overall, z, z_p = z_test_mean(winner_points, overall_points)

        observed = {code: 0 for code in headcount}
        for winner in winners:
            code = department_code(winner["employee_id"])
            observed[code] = observed.get(code, 0) + 1
        expected = {code: len(winners) * headcount[code] / total for code in headcount}

        chi2, df = chi_square_test(
            [observed[code] for code in sorted(headcount)],
            [expected[code] for code in sorted(headcount)],
        )
        chi2_p = chi_square_sf(chi2, df)

        z_ok = z_p > SIGNIFICANCE_LEVEL
        chi_ok = chi2_p > SIGNIFICANCE_LEVEL
        if z_ok and chi_ok:
            conclusion = CONSISTENT_TEXT
        else:
            conclusion = INCONSISTENT_TEXT

        metrics.update(
            {
                "mean_winners": mean_winners,
                "mean_overall": mean_overall,
                "z": z,
                "z_p": z_p,
                "chi2": chi2,
                "chi2_p": chi2_p,
                "df": df,
                "observed": observed,
                "expected": expected,
                "conclusion": conclusion,
            }
        )
        return metrics

    def _fairness_lines(self, employees):
        metrics = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {metrics['generated_at']:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {metrics['total']}",
            f"Total winning records: {metrics['winner_count']}",
        ]

        if not metrics["has_winners"]:
            lines.append("No winners drawn; fairness tests were not performed.")
            return lines

        verdict = lambda p: CONSISTENT_TEXT if p > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT

        lines += [
            "",
            "[1] Participation points: Z-test (winners vs overall)",
            f"  Mean points of winners : {metrics['mean_winners']:.4f}",
            f"  Overall mean points    : {metrics['mean_overall']:.4f}",
            f"  Z statistic            : {metrics['z']:.4f}",
            f"  p-value                : {metrics['z_p']:.4f}",
            f"  Conclusion             : {verdict(metrics['z_p'])}",
            "",
            "[2] Department winner ratios: Chi-square test",
            f"  {'Dept':<8}{'Headcount':<12}{'Dept share':<14}{'Winners':<10}{'Winner share'}",
        ]

        winner_total = metrics["winner_count"]
        for code in sorted(metrics["headcount"]):
            headcount = metrics["headcount"][code]
            observed = metrics["observed"].get(code, 0)
            lines.append(
                f"  {code:<8}{headcount:<12}{headcount / metrics['total'] * 100:<14.2f}"
                f"{observed:<10}{observed / winner_total * 100:.2f}"
            )

        lines += [
            "",
            f"  Chi-square value       : {metrics['chi2']:.4f}",
            f"  Degrees of freedom     : {metrics['df']}",
            f"  p-value                : {metrics['chi2_p']:.4f}",
            f"  Conclusion             : {verdict(metrics['chi2_p'])}",
            "",
            f"Overall conclusion: {metrics['conclusion']}",
        ]
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        """Return the text content of the TXT results file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines += self._render_results(use_color=False)
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report as a TXT file; returns the path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_timestamp_filename(datetime.now())
        directory = self.output_directory or os.getcwd()
        path = os.path.join(directory, filename)
        return self._file_utils.write_text(path, content)
