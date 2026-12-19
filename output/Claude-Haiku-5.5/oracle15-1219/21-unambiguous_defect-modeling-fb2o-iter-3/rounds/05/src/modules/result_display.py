"""Result presentation, fairness report rendering and TXT export."""

import os
from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them as TXT files."""

    RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default.
    PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
    RESULT_FILE_PREFIX = "lottery_result"
    REPORT_FILE_PREFIX = "fairness_report"

    def __init__(self):
        self.results = {}
        self.analyzer = FairnessAnalyzer()
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    def _color_for(self, position):
        if position < len(self.PRIZE_COLORS):
            return self.PRIZE_COLORS[position]
        return ""

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize terminal colours."""
        if not self.results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self._color_for(position) if use_color else ""
            reset = self.RESET if color else ""
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            print(f"{color}{header}{reset}")
            if not winners:
                print("  No winners (draw terminated or no eligible candidates).")
            for index, winner in enumerate(winners, start=1):
                line = (
                    f"  {index:>3}  {winner['name']:<12} {winner['employee_id']:<12} "
                    f"Dept: {winner['employee_id'][:2]:<4} Points: {winner['score']:<6} "
                    f"Tenure: {winner['tenure']} months"
                )
                print(f"{color}{line}{reset}")

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_section(employees)))

    def generate_report_content(self, employees):
        """Return the full text: draw results plus fairness report."""
        lines = self._results_lines()
        lines.extend(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def _results_lines(self):
        lines = ["Cheng Qingdao District 1 Lottery - Draw Results", "=" * 60, ""]
        if not self.results:
            lines.append("No draw results available.")
        for prize_name, winners in self.results.items():
            lines.append(f"=== {prize_name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  No winners (draw terminated or no eligible candidates).")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {index:>3}  {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {winner['employee_id'][:2]} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months"
                )
            lines.append("")
        lines.append("")
        return lines

    @staticmethod
    def _unique_stamp():
        """Timestamp with microseconds, e.g. 20240501_123045_123456."""
        return f"{datetime.now():%Y%m%d_%H%M%S_%f}"

    def _unique_path(self, prefix, stamp):
        """Return a non-existing path for prefix_stamp.txt (adds _n if needed)."""
        candidate = f"{prefix}_{stamp}.txt"
        counter = 1
        while os.path.exists(candidate):
            candidate = f"{prefix}_{stamp}_{counter}.txt"
            counter += 1
        return candidate

    def save_report(self, employees):
        """Save draw results and fairness report as two timestamped TXT files.

        Names: lottery_result_YYYYMMDD_HHMMSS_ffffff.txt and
        fairness_report_YYYYMMDD_HHMMSS_ffffff.txt (same timestamp).
        Returns the path of the fairness report file.
        """
        stamp = self._unique_stamp()
        results_text = "\n".join(self._results_lines()) + "\n"
        report_text = "\n".join(self._fairness_section(employees)) + "\n"
        self.file_utils.write_text(self._unique_path(self.RESULT_FILE_PREFIX, stamp), results_text)
        return self.file_utils.write_text(
            self._unique_path(self.REPORT_FILE_PREFIX, stamp), report_text
        )

    def _fairness_section(self, employees):
        report = self.analyzer.analyze(employees, self.results)
        alpha = self.analyzer.SIGNIFICANCE_LEVEL
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report['generated_at']:%Y-%m-%d %H:%M:%S}",
            f"Winners analysed: {report['winner_count']}",
            "",
            "[Participation points: winners vs. overall mean (Z-test)]",
            f"  Overall mean points: {report['overall_mean_points']:.4f}",
            f"  Overall population std: {report['overall_points_sigma']:.4f}",
            f"  Winners' mean points: {report['winner_mean_points']:.4f}",
            f"  Z-test: z = {report['points_test_statistic']:.4f}, "
            f"p-value = {report['points_p_value']:.4f}",
            "",
            "[Department representation: winners vs. headcount proportion (chi-squared)]",
            f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}",
        ]
        for stat in report["department_statistics"]:
            lines.append(
                f"  {stat['department']:<6}{stat['headcount']:>10}"
                f"{stat['department_proportion'] * 100:>11.2f}%"
                f"{stat['winner_count']:>9}"
                f"{stat['winner_ratio'] * 100:>10.2f}%"
            )
        lines.extend([
            f"  Chi-squared goodness-of-fit: chi2 = {report['department_test_statistic']:.4f}, "
            f"df = {report['department_degrees_of_freedom']}, "
            f"p-value = {report['department_p_value']:.4f}",
            "",
        ])
        if report["winner_count"] == 0:
            verdict = "NOT REASONABLE (no winners to analyse)"
        elif report["is_reasonable"]:
            verdict = "REASONABLE (no significant deviation detected)"
        else:
            verdict = "NOT REASONABLE (significant deviation detected)"
        lines.append(f"Verdict: {verdict}")
        randomness = "REASONABLE" if report["is_reasonable"] else "UNREASONABLE"
        lines.append(f"Randomness check: {randomness}")
        lines.append(f"Randomness mark: {report['mark']}")
        lines.append(
            f"Note: p-value below {alpha} indicates a statistically significant deviation. "
            "Points- or tenure-weighted prizes are designed to favour higher values, "
            "so deviations are expected for those prizes."
        )
        return lines
