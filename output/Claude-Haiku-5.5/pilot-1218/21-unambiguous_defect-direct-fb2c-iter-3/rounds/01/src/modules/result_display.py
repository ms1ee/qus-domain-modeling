"""Result presentation, fairness report generation and TXT export."""

import datetime

from modules.fairness import FairnessAnalyzer, ALPHA, department_of
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# Colors by prize order: 1st = red, 2nd = blue, 3rd = green; others default.
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]
REPORT_WIDTH = 64
RESULT_FILE_PREFIX = "lottery_result"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {
            name: [dict(e) for e in winners] for name, winners in results.items()
        }

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with per-prize terminal colors."""
        print("\n" + "=" * REPORT_WIDTH)
        print("Lottery Results")
        print("=" * REPORT_WIDTH)
        if not self._results:
            print("No draw results available.")
            return

        for index, (prize, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}[{prize}] {len(winners)} winner(s){reset}")
            if not winners:
                print(f"{color}  (No winners: not enough candidates, draw terminated){reset}")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months{reset}"
                )
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results plus fairness report)."""
        generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "=" * REPORT_WIDTH,
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {generated}",
            "=" * REPORT_WIDTH,
            "",
        ]
        lines.extend(self._results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.create_output_path(RESULT_FILE_PREFIX, "txt")
        self._file_utils.write_text_file(path, content)
        return path

    def _results_lines(self):
        lines = ["[Draw Results]"]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize, winners in self._results.items():
            lines.append(f"Prize: {prize} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners (not enough candidates, draw terminated).")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {index}. Name: {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        report = self._analyzer.analyze(employees, self._results)
        lines = [
            "=" * REPORT_WIDTH,
            "Fairness Report",
            "=" * REPORT_WIDTH,
            f"Total employees   : {len(employees)}",
            f"Unique winners    : {report['winner_count']}",
            f"Significance level: {ALPHA}",
            "",
            "[1] Participation points: winners vs. overall mean",
            "    Method: one-sample z-test (population std of all employees as sigma)",
        ]

        mean_test = report["mean_test"]
        if mean_test["available"]:
            z_value = mean_test["z_statistic"]
            if z_value == float("inf"):
                z_text = "inf"
            elif z_value == float("-inf"):
                z_text = "-inf"
            else:
                z_text = f"{z_value:.4f}"
            lines.extend(
                [
                    f"    Overall mean points : {mean_test['overall_mean']:.2f}",
                    f"    Winners mean points : {mean_test['winner_mean']:.2f}",
                    f"    Population std      : {mean_test['population_std']:.4f}",
                    f"    z statistic         : {z_text}",
                    f"    p-value (two-sided) : {mean_test['p_value']:.4f}",
                    "    Conclusion          : "
                    + (
                        "significant difference from overall mean"
                        if mean_test["significant"]
                        else "no significant difference from overall mean"
                    ),
                ]
            )
        else:
            lines.append(f"    Not available: {mean_test['reason']}")

        lines.extend(
            [
                "",
                "[2] Department winner ratios vs. department proportions",
                "    Method: chi-square goodness-of-fit test",
            ]
        )
        dept_test = report["department_test"]
        if dept_test["available"]:
            lines.append(
                f"    {'Dept':<8}{'Winners':>9}{'Expected':>11}"
                f"{'Winner %':>11}{'Share %':>10}"
            )
            total_winners = dept_test["winner_count"]
            for row in dept_test["rows"]:
                winner_pct = (row["observed"] / total_winners * 100) if total_winners else 0.0
                lines.append(
                    f"    {row['department']:<8}{row['observed']:>9}"
                    f"{row['expected']:>11.2f}{winner_pct:>10.2f}%"
                    f"{row['share'] * 100:>9.2f}%"
                )
            lines.extend(
                [
                    f"    Chi-square statistic: {dept_test['chi_square']:.4f}",
                    f"    Degrees of freedom  : {dept_test['degrees_of_freedom']}",
                    f"    p-value             : {dept_test['p_value']:.4f}",
                    "    Conclusion          : "
                    + (
                        "winner distribution deviates from department proportions"
                        if dept_test["significant"]
                        else "winner distribution consistent with department proportions"
                    ),
                ]
            )
            if dept_test["low_expected_departments"]:
                lines.append(
                    f"    Note: {dept_test['low_expected_departments']} department(s) have "
                    "expected count < 5; the chi-square approximation is rough."
                )
        else:
            lines.append(f"    Not available: {dept_test['reason']}")

        lines.extend(["", "[3] Overall Verdict"])
        verdict = report["verdict"]
        if verdict == "REASONABLE":
            lines.append(
                "    Result: REASONABLE - no statistically significant deviation detected."
            )
        elif verdict == "REVIEW RECOMMENDED":
            lines.append(
                "    Result: REVIEW RECOMMENDED - a statistically significant deviation was detected."
            )
            lines.append(
                "    Note: points- or tenure-weighted prizes intentionally favour higher values,"
            )
            lines.append(
                "    so some deviation may be expected by design. Check the weighting rules used."
            )
        else:
            lines.append("    Result: INSUFFICIENT DATA - fairness tests could not be performed.")
        lines.append("=" * REPORT_WIDTH)
        return lines
