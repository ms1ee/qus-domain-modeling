from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
# Colors by prize position in draw order: First = red, Second = blue, Third = green.
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._analyzer = FairnessAnalyzer()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results)

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors for the top three prizes."""
        for line in self._results_lines(colorize=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the text of the TXT report (results and fairness, no color codes)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {FileUtils.now_string()}",
            "Algorithm: A-Res (weighted random sampling)",
            "",
        ]
        lines.extend(self._results_lines(colorize=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        lines.append("")
        return "\n".join(lines)

    def save_report(self, employees):
        """Save the TXT report and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.default_output_path("lottery_result")
        return self._file_utils.write_text(path, content)

    def _results_lines(self, colorize):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            reset = ""
            if colorize and position < len(PRIZE_COLORS):
                color = PRIZE_COLORS[position]
                reset = RESET_COLOR

            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners drawn){reset}")
                continue

            lines.append(f"{color}{'No.':<6}{'Name':<14}{'Employee ID':<14}"
                         f"{'Department':<12}{'Points':<9}{'Tenure(mo)':<11}{reset}")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}{index:<6}{winner['name']:<14}{winner['employee_id']:<14}"
                    f"{winner['employee_id'][:2]:<12}{winner['score']:<9}"
                    f"{winner['tenure']:<11}{reset}"
                )
        return lines

    def _fairness_lines(self, employees):
        analysis = self._analyzer.analyze(employees, self._results)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total participants: {analysis['total_participants']}",
            f"Unique winners: {analysis['winner_count']}",
        ]

        if analysis["winner_count"] == 0:
            lines.append("No winners to evaluate.")
            lines.append(f"Randomness verdict: {analysis['randomness_verdict']}")
            return lines

        z_p = analysis["p_value"]
        chi_p = analysis["chi_square_p_value"]
        lines.extend([
            "--- Z-test (winners' mean points vs overall mean) ---",
            f"Overall mean participation points: {analysis['overall_mean_points']:.4f}",
            f"Winners mean participation points: {analysis['winners_mean_points']:.4f}",
            f"Z-test statistic: {analysis['z_statistic']:.4f}",
            f"P-value (two-tailed): {z_p:.4f}",
        ])
        if z_p < 0.05:
            lines.append("Conclusion: winners' mean points differ significantly from the overall mean (p < 0.05).")
        else:
            lines.append("Conclusion: no significant difference in winners' mean points (p >= 0.05).")

        lines.extend([
            "",
            "--- Chi-squared test (department winner distribution) ---",
            f"Chi-squared statistic: {analysis['chi_square_statistic']:.4f}",
            f"Degrees of freedom: {analysis['chi_square_degrees_of_freedom']}",
            f"P-value: {chi_p:.4f}",
        ])
        if chi_p < 0.05:
            lines.append("Conclusion: department winner ratios differ significantly from department proportions (p < 0.05).")
        else:
            lines.append("Conclusion: no significant difference between winner ratios and department proportions (p >= 0.05).")

        lines.append("")
        lines.append(f"Randomness verdict: {analysis['randomness_verdict']}")
        lines.append("")
        lines.append("Department winner ratios:")
        lines.append(f"{'Dept':<8}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}"
                     f"{'Expected':>10}{'Win Ratio':>11}")
        for row in analysis["department_ratios"]:
            lines.append(
                f"{row['department_code']:<8}{row['headcount']:>10}"
                f"{row['proportion'] * 100:>11.2f}%{row['winners']:>9}"
                f"{row['expected_winners']:>10.2f}"
                f"{row['winner_ratio'] * 100:>10.2f}%"
            )
        return lines
