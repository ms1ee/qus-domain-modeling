"""Result presentation, fairness report and TXT export."""
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, mean, z_test_mean
from utils.text_utils import format_table

ANSI_COLORS = {"red": "\033[31m", "blue": "\033[34m", "green": "\033[32m"}
ANSI_RESET = "\033[0m"
PRIZE_COLOR_ORDER = ["red", "blue", "green"]
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    @staticmethod
    def get_display_color(index):
        if index < len(PRIZE_COLOR_ORDER):
            return PRIZE_COLOR_ORDER[index]
        return "default"

    @staticmethod
    def _colorize(line, color):
        if color == "default" or color not in ANSI_COLORS:
            return line
        return f"{ANSI_COLORS[color]}{line}{ANSI_RESET}"

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    # ----- results -----
    def _results_text(self, use_color):
        if not self.results:
            return "No draw results available."
        headers = ["Index", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]
        lines = ["=== Draw Results ==="]
        for index, (prize, winners) in enumerate(self.results.items()):
            color = self.get_display_color(index)
            group = [f"--- {prize} ({len(winners)} winner(s)) ---"]
            if winners:
                rows = [
                    [i, w["name"], w["employee_id"], w["employee_id"][:2], w["score"], w["tenure"]]
                    for i, w in enumerate(winners, start=1)
                ]
                group.extend(format_table(headers, rows).splitlines())
            else:
                group.append("No winners (not enough candidates or draw terminated).")
            if use_color:
                group = [self._colorize(line, color) for line in group]
            lines.extend(group)
            lines.append("")
        return "\n".join(lines).rstrip()

    def display_results(self):
        print(self._results_text(use_color=True))

    # ----- fairness -----
    def _fairness_text(self, employees):
        if not employees:
            return "No employee data available for the fairness report."
        if not self.results:
            return "No draw results available for the fairness report."
        winners = self._unique_winners()
        if not winners:
            return "No winners were drawn; fairness report is not available."

        all_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        overall_mean = mean(all_scores)
        winners_mean = mean(winner_scores)
        z_score, z_p = z_test_mean(winner_scores, all_scores)

        total_population = len(employees)
        total_winners = len(winners)
        headcount = Counter(e["employee_id"][:2] for e in employees)
        winner_counts = Counter(w["employee_id"][:2] for w in winners)

        departments = sorted(headcount)
        observed = [winner_counts.get(code, 0) for code in departments]
        expected = [total_winners * headcount[code] / total_population for code in departments]
        chi2_stat, chi2_p = chi_square_test(observed, expected)

        z_pass = z_p >= SIGNIFICANCE_LEVEL
        chi_pass = chi2_p >= SIGNIFICANCE_LEVEL
        verdict = "PASS" if (z_pass and chi_pass) else "FAIL"

        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {total_population}",
            f"Unique winners: {total_winners}",
            f"Overall mean participation points: {overall_mean:.2f}",
            f"Winners' mean participation points: {winners_mean:.2f}",
            "",
            "Z-test (winners' mean points vs overall mean):",
            f"  Z-score: {z_score:.4f}",
            f"  p-value (two-sided): {z_p:.4f}",
            f"  Result: {'not significant' if z_pass else 'significant'} at alpha={SIGNIFICANCE_LEVEL}",
            "",
            "Chi-squared test (department winner counts vs department proportions):",
            f"  Degrees of freedom: {max(len(departments) - 1, 0)}",
            f"  Chi-squared statistic: {chi2_stat:.4f}",
            f"  p-value: {chi2_p:.4f}",
            f"  Result: {'not significant' if chi_pass else 'significant'} at alpha={SIGNIFICANCE_LEVEL}",
            "",
            "Department winner ratios vs department proportions:",
        ]
        headers = ["Department", "Headcount", "Population %", "Winners", "Winner %", "Difference"]
        rows = []
        for code in departments:
            pop_ratio = headcount[code] / total_population
            win_count = winner_counts.get(code, 0)
            win_ratio = win_count / total_winners
            rows.append([
                code,
                headcount[code],
                f"{pop_ratio * 100:.2f}%",
                win_count,
                f"{win_ratio * 100:.2f}%",
                f"{(win_ratio - pop_ratio) * 100:+.2f}%",
            ])
        lines.append(format_table(headers, rows))
        lines += [
            "",
            "Automatic randomness check (both Z-test and chi-squared p-values >= "
            f"{SIGNIFICANCE_LEVEL}):",
            f"Randomness check: {verdict}",
        ]
        return "\n".join(lines)

    def display_fairness_report(self, employees):
        print(self._fairness_text(employees))

    # ----- export -----
    def generate_report_content(self, employees):
        header = (
            "Cheng Qingdao District 1 Lottery Report\n"
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}\n"
        )
        return "\n".join([
            header,
            self._results_text(use_color=False),
            "",
            self._fairness_text(employees),
            "",
        ])

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path("lottery_result_fairness", "txt")
        return self.file_utils.write_text(path, content)
