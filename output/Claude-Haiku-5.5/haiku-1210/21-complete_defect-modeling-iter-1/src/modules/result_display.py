"""Result presentation, fairness verification (Z-test and department comparison) and report saving."""

import math
from datetime import datetime

from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
# Index 0 = first prize (red), 1 = second prize (blue), 2 = third prize (green); others default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self._results = {}

    # ----------------------------------------------------------------- results
    def set_results(self, results):
        """Store draw results: {prize name: [employee dicts]} in prize order."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        print("=" * 70)
        print("DRAW RESULTS")
        print("=" * 70)
        for line in self._result_lines(colored=True):
            print(line)

    def _result_lines(self, colored):
        lines = []
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}--- {name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {position}. Name: {winner['name']} | "
                    f"ID: {winner['employee_id']} | "
                    f"Department: {winner['employee_id'][:2]} | "
                    f"Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    # --------------------------------------------------------------- fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results and fairness report)."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "DRAW RESULTS",
            "=" * 70,
        ]
        if self._results:
            lines.extend(self._result_lines(colored=False))
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_timestamped_path("lottery_report")
        return self.file_utils.write_text(path, content)

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    @staticmethod
    def _mean(values):
        return sum(values) / len(values)

    @staticmethod
    def _normal_cdf(x):
        return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

    def _compute_z_test(self, employees, winners):
        """One-sample Z-test: is the mean participation points of winners different from overall mean?"""
        all_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        n_all = len(all_scores)
        n_win = len(winner_scores)

        overall_mean = self._mean(all_scores)
        winner_mean = self._mean(winner_scores)

        if n_all < 2:
            return overall_mean, winner_mean, None, None

        variance = sum((x - overall_mean) ** 2 for x in all_scores) / (n_all - 1)
        std_dev = math.sqrt(variance)

        if std_dev == 0:
            z_score = 0.0
        else:
            z_score = (winner_mean - overall_mean) / (std_dev / math.sqrt(n_win))

        p_value = 2.0 * (1.0 - self._normal_cdf(abs(z_score)))
        p_value = min(max(p_value, 0.0), 1.0)
        return overall_mean, winner_mean, z_score, p_value

    def _department_rows(self, employees, winners):
        total_employees = len(employees)
        total_winners = len(winners)

        headcounts = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            headcounts[code] = headcounts.get(code, 0) + 1

        win_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            win_counts[code] = win_counts.get(code, 0) + 1

        rows = []
        for code in sorted(headcounts):
            proportion = headcounts[code] / total_employees
            wins = win_counts.get(code, 0)
            win_ratio = wins / total_winners if total_winners else 0.0
            rows.append((code, headcounts[code], proportion, wins, win_ratio, win_ratio - proportion))
        return rows

    def _fairness_lines(self, employees):
        winners = self._all_winners()
        lines = ["FAIRNESS REPORT", "=" * 70]

        if not employees:
            lines.append("No employee data available for fairness analysis.")
            lines.append("")
            return lines

        if not winners:
            lines.append("No winners available for fairness analysis.")
            lines.append("")
            return lines

        overall_mean, winner_mean, z_score, p_value = self._compute_z_test(employees, winners)
        lines.append(f"Overall mean participation points: {overall_mean:.2f}")
        lines.append(
            f"Mean participation points of winners: {winner_mean:.2f} "
            f"(based on {len(winners)} winner entries)"
        )

        if z_score is None:
            lines.append("Z-test: not enough employees to compute a statistic.")
        else:
            lines.append("Z-test (winners vs. overall mean):")
            lines.append(f"  Z-score: {z_score:.4f}")
            lines.append(f"  Two-tailed p-value: {p_value:.4f}")
            if p_value < self.SIGNIFICANCE_LEVEL:
                lines.append(
                    f"  Conclusion: significant difference at the "
                    f"{self.SIGNIFICANCE_LEVEL * 100:.0f}% level; winners differ from the overall mean."
                )
            else:
                lines.append(
                    f"  Conclusion: no significant difference at the "
                    f"{self.SIGNIFICANCE_LEVEL * 100:.0f}% level; the draw appears fair."
                )

        lines.append("")
        lines.append("Department comparison (winner share vs. department share):")
        lines.append(
            f"{'Dept':<6}{'Headcount':>10}{'Dept share':>12}{'Winners':>10}"
            f"{'Winner share':>14}{'Difference':>12}"
        )
        for code, headcount, proportion, wins, win_ratio, diff in self._department_rows(employees, winners):
            lines.append(
                f"{code:<6}{headcount:>10}{proportion * 100:>11.2f}%{wins:>10}"
                f"{win_ratio * 100:>13.2f}%{diff * 100:>+11.2f}%"
            )
        lines.append("")
        return lines
