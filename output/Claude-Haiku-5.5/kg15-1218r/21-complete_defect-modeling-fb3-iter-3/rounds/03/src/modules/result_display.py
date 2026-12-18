"""Result presentation, fairness verification and result file saving."""

import os
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, mean, z_test_mean


PRIZE_COLORS = [
    "\033[31m",  # First prize: red
    "\033[34m",  # Second prize: blue
    "\033[32m",  # Third prize: green
]
RESET_COLOR = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05
RESULT_FILE_PREFIX = "lottery_result"
TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self, file_utils=None):
        self._results = {}
        self._file_utils = file_utils or FileUtils()
        self._generated_at = None

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {
            name: list(winners) for name, winners in (results or {}).items()
        }

    # --------------------------------------------------------- result viewing
    def display_results(self):
        """Print winners grouped by prize, colored by prize rank."""
        if not self._results:
            print("No draw results available.")
            return

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners.{reset}")
            for index, winner in enumerate(winners, start=1):
                print(f"{color}{self._format_winner_line(index, winner)}{reset}")
            print()

    @staticmethod
    def _format_winner_line(index, winner):
        employee_id = winner["employee_id"]
        return (
            f"  {index}. Name: {winner['name']} | ID: {employee_id} | "
            f"Department: {employee_id[:2]} | Points: {winner['score']} | "
            f"Tenure: {winner['tenure']} months"
        )

    def _results_text_lines(self):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  No winners.")
            for index, winner in enumerate(winners, start=1):
                lines.append(self._format_winner_line(index, winner))
            lines.append("")
        return lines

    # ------------------------------------------------------------- fairness
    def _all_winners(self):
        winners = []
        for prize_winners in self._results.values():
            winners.extend(prize_winners)
        return winners

    def _compute_fairness(self, employees):
        employees = list(employees or [])
        winners = self._all_winners()

        overall_points = [employee["score"] for employee in employees]
        winner_points = [winner["score"] for winner in winners]

        winner_mean = mean(winner_points)
        overall_mean = mean(overall_points)
        z_score, z_p_value = z_test_mean(winner_points, overall_points)

        total_employees = len(employees)
        total_winners = len(winners)

        headcount = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            headcount[code] = headcount.get(code, 0) + 1

        winner_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        department_rows = []
        for code in sorted(set(headcount) | set(winner_counts)):
            dept_headcount = headcount.get(code, 0)
            dept_winners = winner_counts.get(code, 0)
            proportion = dept_headcount / total_employees if total_employees else 0.0
            winner_ratio = dept_winners / total_winners if total_winners else 0.0
            department_rows.append(
                {
                    "code": code,
                    "headcount": dept_headcount,
                    "proportion": proportion,
                    "winners": dept_winners,
                    "winner_ratio": winner_ratio,
                }
            )

        codes = [row["code"] for row in department_rows]
        observed = [row["winners"] for row in department_rows]
        expected_props = [row["proportion"] for row in department_rows]
        chi_stat, chi_df, chi_p_value = chi_square_test(observed, expected_props)

        return {
            "total_employees": total_employees,
            "total_winners": total_winners,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "z_score": z_score,
            "p_value": z_p_value,
            "departments": department_rows,
            "codes": codes,
            "chi_square": chi_stat,
            "chi_df": chi_df,
            "chi_p_value": chi_p_value,
        }

    def _fairness_text_lines(self, employees):
        data = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        lines.append(f"Total employees: {data['total_employees']}")
        lines.append(f"Total winner entries: {data['total_winners']}")

        if data["total_winners"] == 0:
            lines.append("No winners were drawn; the fairness tests were skipped.")
            lines.append("Randomness Automatic Marking: NOT EVALUATED (no winners).")
            return lines

        lines.append("")
        lines.append("--- Z-test: winners' participation points vs overall mean ---")
        lines.append(f"Mean participation points of winners: {data['winner_mean']:.4f}")
        lines.append(f"Overall mean participation points: {data['overall_mean']:.4f}")
        lines.append(f"Z-score: {data['z_score']:.4f}")
        lines.append(f"P-value (two-sided Z-test): {data['p_value']:.4f}")
        if data["p_value"] < SIGNIFICANCE_LEVEL:
            lines.append("Conclusion: the winners' mean differs significantly from the overall mean (p < 0.05).")
        else:
            lines.append("Conclusion: no significant difference from the overall mean was detected (p >= 0.05).")

        lines.append("")
        lines.append("--- Chi-squared test: department winner distribution vs department proportions ---")
        lines.append(f"Chi-squared statistic: {data['chi_square']:.4f}")
        lines.append(f"Degrees of freedom: {data['chi_df']}")
        lines.append(f"P-value (chi-squared test): {data['chi_p_value']:.4f}")
        if data["chi_df"] == 0:
            lines.append("Conclusion: chi-squared test not applicable (fewer than two departments).")
        elif data["chi_p_value"] < SIGNIFICANCE_LEVEL:
            lines.append("Conclusion: winner distribution differs significantly from department proportions (p < 0.05).")
        else:
            lines.append("Conclusion: no significant deviation from department proportions (p >= 0.05).")

        lines.append("")
        lines.append("Department analysis (department = first 2 digits of employee ID):")
        lines.append(
            "  {:<12}{:>12}{:>14}{:>10}{:>16}".format(
                "Department", "Headcount", "Proportion", "Winners", "Winner Ratio"
            )
        )
        for row in data["departments"]:
            lines.append(
                "  {:<12}{:>12}{:>13.2f}%{:>10}{:>15.2f}%".format(
                    row["code"],
                    row["headcount"],
                    row["proportion"] * 100,
                    row["winners"],
                    row["winner_ratio"] * 100,
                )
            )

        lines.append("")
        lines.append("=== Randomness Automatic Marking ===")
        lines.append(f"Significance level (alpha): {SIGNIFICANCE_LEVEL:.2f}")
        lines.append(f"Z-test p-value: {data['p_value']:.4f}")
        lines.append(f"Chi-squared test p-value: {data['chi_p_value']:.4f}")
        z_passed = data["p_value"] >= SIGNIFICANCE_LEVEL
        chi_passed = data["chi_df"] == 0 or data["chi_p_value"] >= SIGNIFICANCE_LEVEL
        lines.append(f"Z-test result: {'PASS' if z_passed else 'FAIL'}")
        lines.append(
            "Chi-squared test result: "
            + ("NOT APPLICABLE" if data["chi_df"] == 0 else ("PASS" if chi_passed else "FAIL"))
        )
        if z_passed and chi_passed:
            lines.append("Randomness Automatic Marking: PASS (no significant bias detected).")
        else:
            lines.append("Randomness Automatic Marking: FAIL (significant deviation detected; review the draw).")
        return lines

    # -------------------------------------------------------------- outputs
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_text_lines(employees)))

    def _new_timestamp(self):
        self._generated_at = datetime.now()
        return self._generated_at.strftime(TIMESTAMP_FORMAT)

    def generate_report_content(self, employees):
        """Return the full TXT content: header, draw results and fairness report."""
        timestamp = self._new_timestamp()
        file_name = f"{RESULT_FILE_PREFIX}_{timestamp}.txt"
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {self._generated_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Result file name: {file_name}",
            "",
        ]
        lines.extend(self._results_text_lines())
        lines.append("")
        lines.extend(self._fairness_text_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as lottery_result_YYYYMMDD_HHMMSS.txt and return its path.

        The timestamp in the file name matches the 'Result file name' line in the content.
        """
        content = self.generate_report_content(employees)
        timestamp = self._generated_at.strftime(TIMESTAMP_FORMAT)
        file_name = f"{RESULT_FILE_PREFIX}_{timestamp}.txt"
        path = os.path.join(self._file_utils.output_dir, file_name)
        return self._file_utils.write_text(path, content)
