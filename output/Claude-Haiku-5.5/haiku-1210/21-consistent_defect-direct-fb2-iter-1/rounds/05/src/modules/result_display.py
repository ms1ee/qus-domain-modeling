"""Result presentation, fairness analysis and report generation."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, z_test_mean


RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"

ALPHA = 0.05


class ResultDisplay:
    """Shows draw results, fairness reports and saves them to TXT files."""

    # Colours by prize position: First Prize red, Second blue, Third green, others default.
    PRIZE_COLORS = (RED, BLUE, GREEN)

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    # --------------------------------------------------------- result viewing
    def display_results(self):
        """Print winners grouped by prize with coloured text."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""
            reset = RESET if color else ""
            print(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner)} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            print()

    # --------------------------------------------------------------- fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content (results + fairness report)."""
        lines = [
            "=" * 60,
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULTS",
            "=" * 60,
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Employees in pool: {len(employees)}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize, winners in self._results.items():
            lines.append(f"--- {prize} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner)} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_timestamp_filename()
        return self._file_utils.write_text(filename, content)

    # ---------------------------------------------------------------- helpers
    def _fairness_lines(self, employees):
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]
        winners = [w for ws in self._results.values() for w in ws]
        if not employees or not winners:
            lines.append("No winners to analyse.")
            return lines

        unique_winners = len({w["employee_id"] for w in winners})
        lines.append(f"Total prize slots awarded: {len(winners)}")
        lines.append(f"Unique winners: {unique_winners}")

        # 1. Z-test on participation points
        population_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(w["score"]) for w in winners]
        z_result = z_test_mean(winner_scores, population_scores)
        lines.append("")
        lines.append("1. Z-test: participation points of winners vs. overall mean")
        lines.append(f"   Winners' mean points: {z_result['sample_mean']:.4f}")
        lines.append(f"   Overall mean points: {z_result['population_mean']:.4f}")
        lines.append(f"   Population std dev: {z_result['population_std']:.4f}")
        lines.append(f"   Z = {z_result['z']:.4f}")
        lines.append(f"   p-value = {z_result['p_value']:.4f}")
        lines.append(f"   Conclusion: {self._conclusion(z_result['p_value'])}")

        # 2. Chi-square test on department ratios
        department_total = Counter(self._department(e) for e in employees)
        department_won = Counter(self._department(w) for w in winners)
        departments = sorted(department_total)
        total_people = len(employees)
        total_wins = len(winners)

        lines.append("")
        lines.append("2. Chi-square test: department winner ratio vs. department proportion")
        observed = []
        expected = []
        for dept in departments:
            obs = department_won.get(dept, 0)
            exp = total_wins * department_total[dept] / total_people
            observed.append(obs)
            expected.append(exp)
            lines.append(
                f"   Dept {dept}: headcount {department_total[dept]} "
                f"({department_total[dept] / total_people * 100:.2f}%), "
                f"winners {obs}, expected {exp:.2f}"
            )
        if len(departments) < 2:
            lines.append("   Not applicable: fewer than two departments.")
        else:
            chi = chi_square_test(observed, expected)
            lines.append(f"   Chi-square (χ²) = {chi['chi2']:.4f}, df = {chi['df']}")
            lines.append(f"   p-value = {chi['p_value']:.4f}")
            lines.append(f"   Conclusion: {self._conclusion(chi['p_value'])}")
        return lines

    @staticmethod
    def _conclusion(p_value):
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    @staticmethod
    def _department(record):
        return record["employee_id"][:2]
