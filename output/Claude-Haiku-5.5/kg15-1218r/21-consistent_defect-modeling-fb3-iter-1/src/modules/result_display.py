"""Result visualisation, fairness report and TXT export."""

import os
from datetime import datetime

from modules.statistics_tests import SIGNIFICANCE_LEVEL, compute_fairness_metrics
from utils.file_utils import FileUtils


ANSI_RESET = "\033[0m"
PRIZE_COLORS = {
    0: "\033[91m",  # First Prize: red
    1: "\033[94m",  # Second Prize: blue
    2: "\033[92m",  # Third Prize: green
}


class ResultDisplay:
    """Presents draw results, prints the fairness report and saves TXT files.

    results: dict mapping prize name -> list of winner employee dicts
             ("name", "employee_id", "score", "tenure"), in draw order.
    """

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.results = {}
        if os.name == "nt":
            # Enables ANSI escape sequences in classic Windows consoles.
            os.system("")

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------- results
    def show_results(self):
        for line in self._result_lines(use_color=True):
            print(line)

    def _result_lines(self, use_color):
        if not self.results:
            return ["No draw results available."]

        lines = []
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(index, "") if use_color else ""
            reset = ANSI_RESET if color else ""
            lines.append("{}=== {} ({} winner(s)) ==={}".format(
                color, prize_name, len(winners), reset))
            if not winners:
                lines.append("{}  No winners were drawn for this prize.{}".format(color, reset))
            for number, winner in enumerate(winners, start=1):
                lines.append(
                    "{}  {}. {} | ID: {} | Dept: {} | Points: {} | Tenure: {} months{}".format(
                        color, number, winner["name"], winner["employee_id"],
                        winner["employee_id"][:2], winner["score"], winner["tenure"], reset))
            lines.append("")
        return lines

    # ------------------------------------------------------------ fairness
    def _unique_winners(self):
        seen = set()
        winners = []
        for group in self.results.values():
            for winner in group:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        return winners

    def _compute_metrics(self, employees):
        return compute_fairness_metrics(employees, self._unique_winners())

    def display_fairness_report(self, employees):
        for line in self._report_lines(employees):
            print(line)

    def _report_lines(self, employees):
        metrics = self._compute_metrics(employees)
        lines = [
            "=== Fairness Report ===",
            "Generated at: {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            "Population size: {}".format(metrics["population_count"]),
            "Unique winners: {}".format(metrics["winner_count"]),
        ]
        if not metrics["available"]:
            lines.append("Fairness report unavailable: no winners have been drawn.")
            return lines

        z_result = "consistent with randomness" if metrics["z_p_value"] > SIGNIFICANCE_LEVEL \
            else "not consistent with randomness"
        lines += [
            "",
            "[Z-test: participation points of winners vs. overall]",
            "  Overall mean points: {:.4f}".format(metrics["population_mean"]),
            "  Winners' mean points: {:.4f}".format(metrics["winner_mean"]),
            "  Z statistic: {:.4f}".format(metrics["z"]),
            "  p-value: {:.4f} ({})".format(metrics["z_p_value"], z_result),
            "",
            "[Chi-square test: department winner ratios vs. department proportions]",
            "  {:<8} {:>10} {:>12} {:>10} {:>14} {:>12}".format(
                "Dept", "Headcount", "Dept share", "Winners", "Winner share", "Expected"),
        ]
        for dept in metrics["departments"]:
            lines.append("  {:<8} {:>10} {:>12.2%} {:>10} {:>14.2%} {:>12.4f}".format(
                dept["code"], dept["headcount"], dept["population_ratio"],
                dept["winners"], dept["winner_ratio"], dept["expected"]))
        chi_result = "consistent with randomness" if metrics["chi2_p_value"] > SIGNIFICANCE_LEVEL \
            else "not consistent with randomness"
        lines += [
            "  Chi-square value (χ²): {:.4f}".format(metrics["chi2"]),
            "  Degrees of freedom: {}".format(metrics["chi2_df"]),
            "  p-value: {:.4f} ({})".format(metrics["chi2_p_value"], chi_result),
            "",
            "[Conclusion]",
        ]
        if metrics["consistent"]:
            lines.append("Statistically consistent with randomness")
        else:
            lines.append("Not statistically consistent with randomness (p <= 0.05 in at least one test)")
        return lines

    # -------------------------------------------------------------- export
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            "Generated at: {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            "",
            "=== Draw Results ===",
        ]
        lines += self._result_lines(use_color=False)
        lines.append("")
        lines += self._report_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.build_result_path()
        self.file_utils.write_text(path, content)
        return path
