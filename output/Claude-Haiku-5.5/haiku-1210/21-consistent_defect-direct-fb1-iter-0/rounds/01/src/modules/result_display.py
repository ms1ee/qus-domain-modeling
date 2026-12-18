"""Result presentation, fairness verification and report generation."""

import datetime
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, mean, z_test_mean


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT files."""

    ALPHA = 0.05
    RESET = "\033[0m"
    POSITION_COLORS = {
        0: "\033[91m",  # First prize: red
        1: "\033[94m",  # Second prize: blue
        2: "\033[92m",  # Third prize: green
    }

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self, use_color=True):
        """Print winners grouped by prize with prize-specific colors."""
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the text content of the TXT report (without colors)."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt. Returns the file path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename()
        return self._file_utils.write_text(filename, content)

    @staticmethod
    def _department(employee_id):
        return employee_id[:2]

    def _result_lines(self, use_color):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        header_format = "  {:<6}{:<16}{:<14}{:<8}{:<10}{:<12}"
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self.POSITION_COLORS.get(position, "") if use_color else ""
            reset = self.RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners drawn){reset}")
                continue
            lines.append(f"{color}" + header_format.format(
                "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(m)"
            ) + f"{reset}")
            for index, winner in enumerate(winners, start=1):
                row = header_format.format(
                    index,
                    winner["name"],
                    winner["employee_id"],
                    self._department(winner["employee_id"]),
                    winner["score"],
                    winner["tenure"],
                )
                lines.append(f"{color}{row}{reset}")
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = [w for winner_list in self._results.values() for w in winner_list]
        if not winners:
            lines.append("No winners recorded; fairness tests cannot be performed.")
            return lines

        # 1) Z-test on participation points
        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z, p_points = z_test_mean(winner_scores, population_scores)
        lines.append("1) Participation points (Z-test)")
        lines.append(f"   Overall mean points: {mean(population_scores):.4f}")
        lines.append(f"   Winners mean points: {mean(winner_scores):.4f}")
        lines.append(f"   Z = {z:.4f}, p-value = {p_points:.4f}")
        lines.append(f"   Result: {self._verdict(p_points)}")

        # 2) Chi-square test on department distribution
        total_counts = Counter(self._department(e["employee_id"]) for e in employees)
        winner_counts = Counter(self._department(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        departments = sorted(total_counts)
        observed = [winner_counts.get(d, 0) for d in departments]
        expected = [total_counts[d] / total_employees * total_winners for d in departments]
        chi2, df, p_dept = chi_square_test(observed, expected)
        lines.append("2) Department distribution (Chi-square test)")
        for dept, obs, exp in zip(departments, observed, expected):
            lines.append(
                f"   {dept}: population share {total_counts[dept] / total_employees:.2%}, "
                f"winners {obs} ({obs / total_winners:.2%}), expected {exp:.2f}"
            )
        if df <= 0:
            lines.append("   Only one department present; chi-square test is not informative.")
        lines.append(f"   chi² = {chi2:.4f}, df = {df}, p-value = {p_dept:.4f}")
        lines.append(f"   Result: {self._verdict(p_dept)}")

        overall_ok = p_points > self.ALPHA and p_dept > self.ALPHA
        lines.append(
            "Overall: " + ("Statistically consistent with randomness"
                           if overall_ok
                           else "Statistically inconsistent with randomness (at least one test p <= 0.05)")
        )
        return lines

    def _verdict(self, p_value):
        if p_value > self.ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"
