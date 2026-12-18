"""Result presentation, fairness report generation and TXT export."""

import os
from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results grouped by prize and produces fairness reports."""

    # ANSI colors by prize position: first = red, second = blue, third = green.
    COLOR_CODES = ("\033[31m", "\033[34m", "\033[32m")
    RESET_CODE = "\033[0m"
    REPORT_TITLE = "Cheng Qingdao District 1 Lottery Result"
    RESULT_FILE_PREFIX = "lottery_results"

    def __init__(self, file_utils=None, use_color=True):
        self.file_utils = file_utils or FileUtils()
        self.analyzer = FairnessAnalyzer()
        self.results = {}
        self.generated_at = None
        self.use_color = use_color

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of employee dicts."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}
        self.generated_at = datetime.now()

    # ------------------------------------------------------------ result view
    def display_results(self):
        print(self._format_results(colored=self.use_color))

    def _format_results(self, colored=False):
        if not self.results:
            return "No draw results available."
        header = f"{'Idx':>4}  {'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
        lines = []
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = ""
            if colored and position < len(self.COLOR_CODES):
                color = self.COLOR_CODES[position]
            reset = self.RESET_CODE if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners (draw terminated or no candidates).{reset}")
            else:
                lines.append(f"{color}{header}{reset}")
                lines.append(f"{color}{'-' * len(header)}{reset}")
                for index, employee in enumerate(winners, start=1):
                    row = (
                        f"{index:>4}  {employee['name']:<12}{employee['employee_id']:<14}"
                        f"{employee['employee_id'][:2]:<6}{employee['score']:>8}"
                        f"{employee['tenure']:>11}"
                    )
                    lines.append(f"{color}{row}{reset}")
            lines.append("")
        return "\n".join(lines)

    # --------------------------------------------------------------- fairness
    def _fairness_lines(self, employees):
        analysis = self.analyzer.analyze(employees, self.results)
        lines = [
            "Fairness Report",
            "-" * 60,
            f"Total employees: {analysis['total_employees']}",
            f"Unique winners: {analysis['winner_count']}",
            f"Overall mean participation points: {analysis['overall_mean']:.2f}",
            f"Mean participation points of winners: {analysis['winner_mean']:.2f}",
            "",
            "Z-test (mean points of winners vs overall mean):",
            f"  Z-score: {analysis['z_score']:.4f}",
            f"  P-value (two-tailed): {analysis['p_value']:.4f}",
        ]
        if analysis["winner_count"] == 0:
            lines.append("  Conclusion: No winners to evaluate.")
        elif analysis["significant"]:
            lines.append(
                "  Conclusion: Winners' mean points differ significantly from the overall mean (p < 0.05)."
            )
        else:
            lines.append(
                "  Conclusion: No significant difference between winners' mean points and the overall mean (p >= 0.05)."
            )
        lines += [
            "",
            "Chi-squared test (department winner distribution vs headcount proportion):",
            f"  Chi-squared statistic: {analysis['chi2_statistic']:.4f}",
            f"  Degrees of freedom: {analysis['chi2_df']}",
            f"  P-value: {analysis['chi2_p_value']:.4f}",
        ]
        if analysis["winner_count"] == 0:
            lines.append("  Conclusion: No winners to evaluate.")
        elif analysis["chi2_significant"]:
            lines.append(
                "  Conclusion: Department winner distribution differs significantly from headcount proportions (p < 0.05)."
            )
        else:
            lines.append(
                "  Conclusion: No significant difference in department winner distribution (p >= 0.05)."
            )
        lines += [
            "",
            "Department comparison (winner ratio vs department proportion):",
            f"{'Dept':<8}{'Headcount':>10}{'Proportion':>13}{'Winners':>10}{'Win ratio':>12}",
        ]
        for row in analysis["departments"]:
            lines.append(
                f"{row['code']:<8}{row['headcount']:>10}{row['proportion'] * 100:>12.2f}%"
                f"{row['winners']:>10}{row['winner_ratio'] * 100:>11.2f}%"
            )
        return lines

    def display_fairness_report(self, employees):
        if not self.results:
            print("No draw results available. Run a lottery first.")
            return
        print("\n".join(self._fairness_lines(employees)))

    # ----------------------------------------------------------------- export
    def generate_report_content(self, employees):
        generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            self.REPORT_TITLE,
            "=" * 60,
            f"Generated at: {generated}",
            "",
            "Draw Results",
            "=" * 60,
            self._format_results(colored=False),
            "=" * 60,
        ]
        if self.results:
            lines.extend(self._fairness_lines(employees))
        else:
            lines.append("Fairness Report: no draw results available.")
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        file_path = self.file_utils.build_timestamped_path(self.RESULT_FILE_PREFIX, "txt")
        self.file_utils.write_text_file(file_path, content)
        return os.path.abspath(file_path)
