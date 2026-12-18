"""Result presentation and fairness verification."""
import math
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from modules.statistics_tests import chi_square_gof_test
from utils.file_utils import FileUtils


class ResultDisplay:
    SIGNIFICANCE_LEVEL = 0.01
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green
    ANSI_RESET = "\033[0m"
    OUTPUT_DIR = "output"
    REPORT_PREFIX = "lottery_fairness_report"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self, use_color=True):
        """Print winners grouped by prize with colors for the first three prizes."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""
            prefix = color if (use_color and color) else ""
            suffix = self.ANSI_RESET if prefix else ""
            print(f"{prefix}=== {prize_name} ({len(winners)} winner(s)) ==={suffix}")
            if not winners:
                print("  No winners (draw terminated or no eligible candidates).")
            for position, winner in enumerate(winners, start=1):
                print(f"{prefix}  {position}. {self._winner_line(winner)}{suffix}")

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery - Draw Report",
            f"Generated at: {now}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(
            self.REPORT_PREFIX, "txt", directory=self.OUTPUT_DIR)
        return self._file_utils.write_text(path, content)

    # ---- helpers -------------------------------------------------------

    @staticmethod
    def _winner_line(winner):
        return (f"{winner['name']} | ID: {winner['employee_id']} | "
                f"Dept: {get_department(winner['employee_id'])} | "
                f"Points: {winner['score']} | Tenure: {winner['tenure']} months")

    def _results_lines(self):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for prize_name, winners in self._results.items():
            lines.append(f"[{prize_name}] {len(winners)} winner(s)")
            if not winners:
                lines.append("  No winners.")
            for position, winner in enumerate(winners, start=1):
                lines.append(f"  {position}. {self._winner_line(winner)}")
        return lines

    def _all_winners(self):
        return [w for winners in self._results.values() for w in winners]

    @staticmethod
    def _format_p(p_value):
        return "<0.0001" if p_value < 0.0001 else f"{p_value:.4f}"

    @staticmethod
    def _z_test(sample_mean, sample_size, population_mean, population_sd):
        """Two-sided z-test of a sample mean against a population mean with known sigma.

        Returns (z statistic, two-sided p-value).
        """
        if population_sd == 0:
            if sample_mean == population_mean:
                return 0.0, 1.0
            return math.copysign(math.inf, sample_mean - population_mean), 0.0
        z_stat = (sample_mean - population_mean) / (population_sd / math.sqrt(sample_size))
        p_value = math.erfc(abs(z_stat) / math.sqrt(2.0))
        return z_stat, p_value

    def _fairness_lines(self, employees):
        alpha = self.SIGNIFICANCE_LEVEL
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            lines.append("Randomness marking: INCONCLUSIVE")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            lines.append("Randomness marking: INCONCLUSIVE")
            return lines

        total = len(employees)
        lines.append(f"Total employees: {total}; winner entries evaluated: {len(winners)}")
        verdicts = []

        # 1. Participation points: z-test of winners' mean vs overall mean
        scores_all = [e["score"] for e in employees]
        population_mean = sum(scores_all) / total
        population_sd = math.sqrt(sum((s - population_mean) ** 2 for s in scores_all) / total)
        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        lines.append("")
        lines.append("1. Participation points (z-test: winners' mean vs overall mean)")
        lines.append(f"   Overall mean points: {population_mean:.2f} (std dev {population_sd:.2f})")
        lines.append(f"   Winners mean points: {winner_mean:.2f} (n = {len(winner_scores)})")
        z_stat, z_p = self._z_test(winner_mean, len(winner_scores), population_mean, population_sd)
        passed_points = z_p >= alpha
        verdicts.append(passed_points)
        lines.append(f"   z = {z_stat:.4f}, two-sided p-value = {self._format_p(z_p)}")
        lines.append("   Conclusion: " + ("no significant difference from the overall mean"
                                          if passed_points else
                                          "significant difference from the overall mean"))

        # 2. Department representation: chi-squared goodness-of-fit
        dept_population = Counter(get_department(e["employee_id"]) for e in employees)
        dept_winners = Counter(get_department(w["employee_id"]) for w in winners)
        departments = sorted(dept_population)
        observed = [dept_winners.get(d, 0) for d in departments]
        expected = [len(winners) * dept_population[d] / total for d in departments]
        lines.append("")
        lines.append("2. Department representation (chi-squared goodness-of-fit)")
        lines.append("   Dept | Employees | Share    | Expected | Observed")
        for dept, obs, exp in zip(departments, observed, expected):
            share = dept_population[dept] / total
            lines.append(f"   {dept:<4} | {dept_population[dept]:>9} | {share:7.2%} | "
                         f"{exp:8.2f} | {obs:>8}")
        if len(departments) >= 2:
            chi2, df, p_value = chi_square_gof_test(observed, expected)
            passed_dept = p_value >= alpha
            verdicts.append(passed_dept)
            small = sum(1 for e in expected if e < 5)
            lines.append(f"   chi2 = {chi2:.4f}, df = {df}, p-value = {self._format_p(p_value)}")
            if small:
                lines.append(f"   Warning: {small} department(s) have expected count < 5; "
                             f"the test is approximate.")
            lines.append("   Conclusion: " + ("winner ratios are consistent with department proportions"
                                              if passed_dept else
                                              "winner ratios deviate from department proportions"))
        else:
            lines.append("   Only one department; chi-squared test not applicable.")

        # Verdict marking
        lines.append("")
        if not verdicts:
            marking = "INCONCLUSIVE"
            verdict = "INCONCLUSIVE (insufficient data for statistical tests)"
        elif all(verdicts):
            marking = "PASS"
            verdict = "PASS - REASONABLE (results look reasonable)"
        else:
            marking = "FAIL"
            verdict = "FAIL - UNREASONABLE (results do not look reasonable)"
        lines.append(f"Randomness marking: {marking}")
        lines.append(f"Overall verdict: {verdict}")
        lines.append("Note: under points- or tenure-based weighting, winners are expected to "
                     "differ from the overall mean; a significant result may reflect the "
                     "chosen weighting rule rather than bias.")
        return lines
