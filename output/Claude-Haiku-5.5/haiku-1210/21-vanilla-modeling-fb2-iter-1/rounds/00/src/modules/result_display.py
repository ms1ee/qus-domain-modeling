"""Result presentation, fairness report generation and TXT export."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import chi_square_test, mean, z_test

COLOR_RESET = "\033[0m"
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # First: red, Second: blue, Third: green
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Holds draw results and produces displays, reports and saved files."""

    def __init__(self):
        self._results = {}
        self._drawn_at = None

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}
        self._drawn_at = datetime.now()

    def display_results(self, use_color=True):
        """Print winners grouped by prize, colored by prize rank."""
        for line in self._result_lines(use_color=use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Draw time: {self._drawn_at:%Y-%m-%d %H:%M:%S}" if self._drawn_at else "Draw time: N/A",
            f"Total employees: {len(employees)}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        file_utils = FileUtils()
        filename = file_utils.make_result_filename()
        content = self.generate_report_content(employees)
        return file_utils.write_text_file(filename, content)

    # ----- internal helpers -------------------------------------------------

    def _result_lines(self, use_color):
        lines = ["=== Lottery Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items()):
            if use_color and position < len(PRIZE_COLORS):
                color, reset = PRIZE_COLORS[position], COLOR_RESET
            else:
                color, reset = "", ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (No winners: draw terminated due to insufficient candidates)")
                continue
            for index, emp in enumerate(winners, start=1):
                dept = emp["employee_id"][:2]
                lines.append(
                    f"{color}  {index}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {dept} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
        return lines

    def _unique_winners(self):
        seen = set()
        winners = []
        for winner_list in self._results.values():
            for emp in winner_list:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    winners.append(emp)
        return winners

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available; fairness tests skipped.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners recorded; fairness tests skipped.")
            return lines

        # Z-test: participation points of winners vs overall population.
        all_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z_value, z_p = z_test(winner_scores, all_scores)
        lines.append(
            f"Z-test (participation points): winners mean = {mean(winner_scores):.4f}, "
            f"overall mean = {mean(all_scores):.4f}, z = {z_value:.4f}, p-value = {z_p:.4f}"
        )

        # Chi-square test: department winner counts vs department proportions.
        headcount = Counter(e["employee_id"][:2] for e in employees)
        winner_counts = Counter(w["employee_id"][:2] for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        departments = sorted(headcount)
        observed = [winner_counts.get(d, 0) for d in departments]
        expected = [total_winners * headcount[d] / total_employees for d in departments]
        chi2, chi_p, df = chi_square_test(observed, expected)
        lines.append(
            f"Chi-square test (department ratios): chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}"
        )

        if z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05)")
        return lines
