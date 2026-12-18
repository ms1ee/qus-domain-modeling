"""Result presentation, fairness report generation and TXT export."""

from collections import Counter
from datetime import datetime

from utils import stat_utils
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports."""

    COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green
    RESET = "\033[0m"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        print("\n".join(self._results_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the text content of the TXT report."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            "",
        ]
        lines += self._results_lines(colored=False)
        lines.append("")
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("lottery_report", "txt")
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _dept(employee):
        return employee["employee_id"][:2]

    def _unique_winners(self):
        unique = {}
        for winners in self.results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _results_lines(self, colored):
        if not self.results:
            return ["No draw results available."]
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self.COLORS.get(position, "") if colored else ""
            reset = self.RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners){reset}")
            for index, w in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. Name: {w['name']} | ID: {w['employee_id']} | "
                    f"Dept: {self._dept(w)} | Points: {w['score']} | "
                    f"Tenure: {w['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        population = list(employees or [])
        total_n = len(population)
        winners = self._unique_winners()
        win_n = len(winners)

        if total_n == 0:
            return lines + ["No employee data available."]
        if win_n == 0:
            return lines + ["No winners recorded; fairness test not applicable."]

        pop_scores = [e["score"] for e in population]
        win_scores = [w["score"] for w in winners]
        overall_mean = stat_utils.mean(pop_scores)
        winners_mean = stat_utils.mean(win_scores)
        lines.append(f"Total employees: {total_n}")
        lines.append(f"Unique winners: {win_n}")
        lines.append(f"Mean points of winners: {winners_mean:.2f}")
        lines.append(f"Overall mean points: {overall_mean:.2f}")

        test = stat_utils.z_test_mean(win_scores, pop_scores)
        if test is None:
            lines.append("Z-test not applicable (population standard deviation is zero).")
        else:
            z, p_value = test
            alpha = self.SIGNIFICANCE_LEVEL
            verdict = "significant" if p_value < alpha else "not significant"
            lines.append("Z-test: winners' mean points vs overall mean points")
            lines.append(f"Z-test statistic (Z): {z:.4f}")
            lines.append(f"Z-test p-value (two-sided): {p_value:.4f}")
            lines.append(f"Conclusion: difference is {verdict} at alpha = {alpha} "
                         f"(p-value = {p_value:.4f})")

        lines.append("")
        lines.append("Department comparison (headcount share vs winner share):")
        lines.append(f"{'Dept':<6}{'Headcount':>10}{'Share%':>10}"
                     f"{'Winners':>10}{'WinShare%':>12}{'Diff(pp)':>10}")
        pop_counts = Counter(self._dept(e) for e in population)
        win_counts = Counter(self._dept(w) for w in winners)
        for dept in sorted(set(pop_counts) | set(win_counts)):
            head = pop_counts.get(dept, 0)
            won = win_counts.get(dept, 0)
            head_share = head / total_n * 100
            win_share = won / win_n * 100
            lines.append(f"{dept:<6}{head:>10}{head_share:>10.2f}{won:>10}"
                         f"{win_share:>12.2f}{win_share - head_share:>+10.2f}")
        return lines
