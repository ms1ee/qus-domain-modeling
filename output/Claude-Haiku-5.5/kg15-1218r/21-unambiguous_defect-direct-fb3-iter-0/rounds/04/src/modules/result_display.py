"""Result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_goodness_of_fit, z_test_mean
from utils.table_utils import format_table

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05
RESULT_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self._results = {}

    def set_results(self, results):
        """Store draw results: dict mapping prize name to list of winners."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    @staticmethod
    def _result_rows(winners):
        return [[index, w["name"], w["employee_id"], get_department(w["employee_id"]),
                 w["score"], w["tenure"]]
                for index, w in enumerate(winners, start=1)]

    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            print("{}=== {} ({} winner(s)) ==={}".format(color, name, len(winners), reset))
            if not winners:
                print("{}  No winners (draw terminated or no eligible candidates).{}".format(
                    color, reset))
            else:
                for line in format_table(RESULT_HEADERS, self._result_rows(winners)):
                    print("{}{}{}".format(color, line, reset))
            print()

    def _results_lines(self):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for name, winners in self._results.items():
            lines.append("")
            lines.append("{} ({} winner(s))".format(name, len(winners)))
            if not winners:
                lines.append("  No winners (draw terminated or no eligible candidates).")
            else:
                lines.extend("  " + line
                             for line in format_table(RESULT_HEADERS, self._result_rows(winners)))
        return lines

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _compute_fairness(self, employees):
        """Return fairness statistics, or None if there is nothing to evaluate."""
        winners = self._unique_winners()
        if not employees or not winners:
            return None
        total = len(employees)
        scores = [e["score"] for e in employees]
        overall_mean = sum(scores) / total
        population_sd = math.sqrt(sum((s - overall_mean) ** 2 for s in scores) / total)
        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)

        z_stat, p_z = z_test_mean(winner_scores, overall_mean, population_sd)

        population = Counter(get_department(e["employee_id"]) for e in employees)
        won = Counter(get_department(w["employee_id"]) for w in winners)
        dept_rows = []
        observed = []
        expected = []
        for dept in sorted(population):
            count = population[dept]
            expected_count = len(winners) * count / total
            won_count = won.get(dept, 0)
            dept_rows.append([dept, count, "{:.2%}".format(count / total), won_count,
                              "{:.2%}".format(won_count / len(winners)),
                              "{:.2f}".format(expected_count)])
            observed.append(won_count)
            expected.append(expected_count)
        chi2, df_chi, p_chi = chi_square_goodness_of_fit(observed, expected)

        small_expected = any(0 < e < 5 for e in expected)
        return {
            "total": total,
            "unique_winners": len(winners),
            "overall_mean": overall_mean,
            "population_sd": population_sd,
            "winner_mean": winner_mean,
            "z_stat": z_stat,
            "p_z": p_z,
            "dept_rows": dept_rows,
            "chi2": chi2,
            "df_chi": df_chi,
            "p_chi": p_chi,
            "small_expected": small_expected,
        }

    def _fairness_lines(self, employees):
        stats = self._compute_fairness(employees)
        lines = ["=== Fairness Report ===",
                 "Generated at: {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))]
        if stats is None:
            lines.append("No winners to evaluate.")
            return lines

        lines.append("Total employees: {}".format(stats["total"]))
        lines.append("Unique winners: {}".format(stats["unique_winners"]))
        lines.append("")
        lines.append("1) Participation points: winners' mean vs. overall mean "
                     "(two-sided Z-test)")
        lines.append("   Overall mean points: {:.2f}".format(stats["overall_mean"]))
        lines.append("   Population standard deviation: {:.4f}".format(stats["population_sd"]))
        lines.append("   Winners' mean points: {:.2f}".format(stats["winner_mean"]))
        lines.append("   Z-test: z = {:.4f}, two-sided p-value = {:.4f}".format(
            stats["z_stat"], stats["p_z"]))
        lines.append("")
        lines.append("2) Department winner ratios vs. department proportions "
                     "(Chi-squared goodness-of-fit test)")
        table_lines = format_table(
            ["Department", "Headcount", "Headcount share", "Winners",
             "Winner share", "Expected winners"],
            stats["dept_rows"])
        lines.extend("   " + line for line in table_lines)
        if len(stats["dept_rows"]) < 2:
            lines.append("   Chi-squared test not applicable (fewer than 2 departments).")
        else:
            lines.append("   Chi-squared: chi2 = {:.4f}, df = {}, p-value = {:.4f}".format(
                stats["chi2"], stats["df_chi"], stats["p_chi"]))
            if stats["small_expected"]:
                lines.append("   Note: some expected counts are below 5; the chi-squared "
                             "approximation is approximate.")
        lines.append("")

        reasonable = (stats["p_z"] >= SIGNIFICANCE_LEVEL
                      and (len(stats["dept_rows"]) < 2 or stats["p_chi"] >= SIGNIFICANCE_LEVEL))
        if reasonable:
            lines.append("Randomness check (automatic marking): PASS - reasonable. No "
                         "statistically significant deviation was found (alpha = 0.05); the "
                         "result is marked as reasonable.")
        else:
            lines.append("Randomness check (automatic marking): FAIL - unreasonable. A "
                         "statistically significant deviation was found (p < 0.05). This may "
                         "be expected if a points-based or tenure-based weighting rule was "
                         "used; otherwise review the draw.")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content (draw results and fairness report)."""
        header = ["Cheng Qingdao District 1 Lottery Report",
                  "Generated at: {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                  ""]
        body = self._results_lines() + [""] + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the TXT report with a timestamped name. Returns the file path."""
        content = self.generate_report_content(employees)
        return FileUtils().save_text(content, prefix=FileUtils.RESULT_PREFIX, directory=".")
