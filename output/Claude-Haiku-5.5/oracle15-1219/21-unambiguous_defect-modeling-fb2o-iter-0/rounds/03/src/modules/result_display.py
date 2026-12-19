"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green
REPORT_PREFIX = "lottery_result"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery (order preserved = draw order)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------------ results
    def _format_results(self, use_color):
        lines = ["=== Lottery Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append("{}--- {} ({} winner(s)) ---{}".format(color, prize_name, len(winners), reset))
            if not winners:
                lines.append("{}  (no winners: draw terminated or no candidates){}".format(color, reset))
                continue
            lines.append("{}{:<6}{:<16}{:<14}{:<8}{:<10}{:<14}{}".format(
                color, "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(mo)", reset))
            for number, winner in enumerate(winners, start=1):
                lines.append("{}{:<6}{:<16}{:<14}{:<8}{:<10}{:<14}{}".format(
                    color, number, winner["name"], winner["employee_id"],
                    self._analyzer.department_code(winner["employee_id"]),
                    winner["score"], winner["tenure"], reset))
        return lines

    def display_results(self):
        print("\n".join(self._format_results(use_color=True)))

    # ------------------------------------------------------------------ fairness
    def _fairness_lines(self, employees):
        analysis = self._analyzer.analyze(employees, self._results)
        lines = [
            "=== Fairness Report ===",
            "Generated at: {}".format(analysis["generated_at"].strftime("%Y-%m-%d %H:%M:%S")),
            "Overall mean participation points ({} employees): {:.2f}".format(
                len(employees), analysis["overall_mean"]),
        ]
        if analysis["winner_count"] == 0:
            lines.append("No winners to analyze.")
            lines.append("Randomness marking: {}".format(analysis["marking"]))
            lines.append("Verdict: {}".format(analysis["verdict"]))
            return lines

        lines.append("Number of winner entries: {}".format(analysis["winner_count"]))
        lines.append("Mean participation points of winners: {:.2f}".format(analysis["winner_mean"]))
        lines.append("")

        lines.append("[1] Participation points: winners' mean vs. overall mean")
        z_test = analysis["z_test"]
        if z_test is not None:
            lines.append("    Test: {}".format(z_test["testName"]))
            lines.append("    z = {:.4f}, p-value = {:.4f}, alpha = {:.2f}".format(
                z_test["statistic"], z_test["pValue"], z_test["significanceLevel"]))
        else:
            lines.append("    Z-test not available.")
        lines.append("")

        lines.append("[2] Department winner ratios vs. department proportions")
        lines.append("    {:<8}{:>10}{:>12}{:>10}{:>12}{:>12}".format(
            "Dept", "Headcount", "Share(%)", "Winners", "Win(%)", "Expected"))
        for row in analysis["department_rows"]:
            expected = row["expected"] if row["expected"] is not None else 0.0
            lines.append("    {:<8}{:>10}{:>12.2f}{:>10}{:>12.2f}{:>12.2f}".format(
                row["code"], row["headcount"], row["proportion"] * 100,
                row["winners"], row["winner_ratio"] * 100, expected))
        chi_test = analysis["chi_test"]
        if chi_test is not None:
            lines.append("    Test: {}".format(chi_test["testName"]))
            lines.append("    chi2 = {:.4f}, df = {}, p-value = {:.4f}, alpha = {:.2f}".format(
                chi_test["statistic"], chi_test["degreesOfFreedom"], chi_test["pValue"],
                chi_test["significanceLevel"]))
            if not chi_test.get("valid", True):
                lines.append("    (informational only: expected counts below 5)")
        else:
            lines.append("    Chi-squared test not available.")
        lines.append("")

        if analysis["notes"]:
            lines.append("Notes:")
            for note in analysis["notes"]:
                lines.append("  - {}".format(note))
            lines.append("")
        lines.append("Randomness marking: {}".format(analysis["marking"]))
        lines.append("Verdict: {}".format(analysis["verdict"]))
        return lines

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------------ export
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            "Generated at: {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            "Algorithm: A-Res (weighted random sampling without replacement)",
            "",
        ]
        lines.extend(self._format_results(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(REPORT_PREFIX, content, extension="txt")
