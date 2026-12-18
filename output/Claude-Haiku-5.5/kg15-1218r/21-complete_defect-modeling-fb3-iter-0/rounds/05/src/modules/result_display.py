"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.fairness import compute_fairness
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    COLOR_CODES = {
        "red": "\033[31m",
        "blue": "\033[34m",
        "green": "\033[32m",
        "default": "\033[0m",
    }
    RESET = "\033[0m"
    PRIZE_COLORS = ("red", "blue", "green")  # first, second, third prize by draw order
    TABLE_HEADERS = ("Index", "Name", "Employee ID", "Department", "Points", "Tenure(months)")
    SIGNIFICANCE_LEVEL = 0.05
    RESULT_FILE_PREFIX = "lottery_results"
    RESULT_FILE_DIRECTORY = "."

    def __init__(self):
        self._results = {}
        self._generated_at = None
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results) if results else {}
        self._generated_at = datetime.now()

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        if not self._results:
            print("No draw results available.")
            return
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report (results + fairness)."""
        lines = [f"Report generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ""]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report as lottery_results_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(
            self.RESULT_FILE_PREFIX,
            directory=self.RESULT_FILE_DIRECTORY,
        )
        return self._file_utils.write_text(path, content)

    def _prize_color(self, index):
        if index < len(self.PRIZE_COLORS):
            return self.PRIZE_COLORS[index]
        return "default"

    def _colorize(self, text, color_name):
        return f"{self.COLOR_CODES[color_name]}{text}{self.RESET}"

    def _result_lines(self, colored):
        lines = ["=== Lottery Results ==="]
        if self._generated_at:
            lines.append(f"Draw time: {self._generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
        if not self._results:
            lines.append("No draw results available.")
            return lines

        row_format = "{:<8}{:<16}{:<14}{:<14}{:<10}{}"
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self._prize_color(index)
            header = f"[{prize_name}] - {len(winners)} winner(s)"
            lines.append("")
            lines.append(self._colorize(header, color) if colored else header)
            if not winners:
                lines.append("  No winners (draw terminated or no eligible candidates).")
                continue

            table_header = row_format.format(*self.TABLE_HEADERS)
            lines.append(self._colorize(table_header, color) if colored else table_header)
            for position, winner in enumerate(winners, start=1):
                row = row_format.format(
                    position,
                    winner["name"],
                    winner["employee_id"],
                    winner["employee_id"][:2],
                    winner["score"],
                    winner["tenure"],
                )
                lines.append(self._colorize(row, color) if colored else row)
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available for the fairness report.")
            return lines

        report = compute_fairness(employees, self._results)
        lines.append(
            f"Population: {report['population_size']} employees, "
            f"overall mean points: {report['overall_mean']:.2f} "
            f"(std dev {report['overall_std']:.2f})"
        )
        lines.append(f"Unique prize winners: {report['unique_winners']}")

        if report["unique_winners"] == 0:
            lines.append("Winners mean points: N/A (no winners)")
            lines.append("Z-test: not available (no winners).")
        else:
            lines.append(f"Winners mean points: {report['winners_mean']:.2f}")
            z_score = report["z_score"]
            p_value = report["p_value"]
            lines.append("Z-test (winners' mean points vs overall mean):")
            if z_score is None or p_value is None:
                lines.append("  Z-score: N/A")
                lines.append("  p-value: N/A")
                lines.append("  Conclusion: Z-test not available.")
            else:
                lines.append(f"  Z-score: {z_score:.4f}")
                lines.append(f"  p-value (two-sided): {p_value:.4f}")
                if p_value < self.SIGNIFICANCE_LEVEL:
                    conclusion = (
                        "The winners' mean points differ significantly from the overall mean "
                        f"(p < {self.SIGNIFICANCE_LEVEL})."
                    )
                else:
                    conclusion = (
                        "No significant difference between the winners' mean points and the "
                        f"overall mean (p >= {self.SIGNIFICANCE_LEVEL})."
                    )
                lines.append(f"  Conclusion: {conclusion}")

        lines.append("")
        lines.append("Department winner ratios:")
        header_format = "{:<8}{:<12}{:<14}{:<10}{:<14}{}"
        lines.append(header_format.format(
            "Dept", "Headcount", "Proportion", "Winners", "Winner ratio", "Difference"
        ))
        for row in report["departments"]:
            lines.append(header_format.format(
                row["code"],
                row["headcount"],
                f"{row['proportion'] * 100:.2f}%",
                row["winners"],
                f"{row['winner_ratio'] * 100:.2f}%",
                f"{row['difference'] * 100:+.2f}%",
            ))

        lines.append("")
        lines.append("Chi-squared test (department winner counts vs expected from proportions):")
        chi_square = report["chi_square"]
        chi_p = report["chi_square_p_value"]
        if chi_square is None or chi_p is None:
            lines.append("  Chi-squared: N/A (not enough departments or winners)")
        else:
            lines.append(f"  Chi-squared statistic: {chi_square:.4f}")
            lines.append(f"  Degrees of freedom: {report['chi_square_df']}")
            lines.append(f"  p-value: {chi_p:.4f}")
            if chi_p < self.SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: Winner distribution differs significantly from department proportions.")
            else:
                lines.append("  Conclusion: No significant deviation from department proportions.")
        return lines
