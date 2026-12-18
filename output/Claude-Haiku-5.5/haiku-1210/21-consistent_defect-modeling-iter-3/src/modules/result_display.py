"""Result presentation, fairness report rendering and TXT export."""

from datetime import datetime

from modules.statistics_utils import (
    SIGNIFICANCE_LEVEL,
    StatisticalTest,
    compute_fairness,
    dept_code,
)
from utils.file_utils import FileUtils
from utils.table_utils import format_table

PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green
RESET_COLOR = "\033[0m"


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()
        self.output_dir = "."

    def set_results(self, results):
        self.results = {name: [dict(w) for w in winners] for name, winners in results.items()}

    def _all_winners(self):
        winners = []
        for group in self.results.values():
            winners.extend(group)
        return winners

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        for position, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"\n{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners (draw terminated or no candidates).{reset}")
                continue
            for line in self._winner_table(winners).splitlines():
                print(f"{color}{line}{reset}")

    def _winner_table(self, winners):
        rows = [[i, w["name"], w["employee_id"], dept_code(w["employee_id"]), w["score"], w["tenure"]]
                for i, w in enumerate(winners, start=1)]
        return format_table(["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"], rows)

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        for name, winners in self.results.items():
            lines.append(f"=== {name} ({len(winners)} winner(s)) ===")
            if winners:
                lines.append(self._winner_table(winners))
            else:
                lines.append("No winners (draw terminated or no candidates).")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self.file_utils.save_results_file(content, self.output_dir)

    def _fairness_lines(self, employees):
        fairness = compute_fairness(employees, self._all_winners())
        now = datetime.now()
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            f"Eligible employees: {len(employees)}",
            f"Winner records: {fairness.winner_count}",
            "",
            "[Test 1] Z-test: mean participation points of winners vs overall mean",
            f"  Overall mean points: {fairness.population_mean:.4f}",
            f"  Overall SD of points: {fairness.population_sd:.4f}",
        ]
        if fairness.winners_mean is not None:
            lines.append(f"  Winners mean points: {fairness.winners_mean:.4f}")
        lines.extend(self._test_lines(fairness.z_test, is_chi_square=False))
        lines.append("")

        lines.append("[Test 2] Chi-square test: department winner ratio vs department proportion")
        rows = [[r.code, r.headcount, f"{r.proportion * 100:.2f}%", f"{r.expected:.2f}", r.observed]
                for r in fairness.department_rows]
        if rows:
            lines.extend(format_table(
                ["Department", "Headcount", "Proportion", "Expected winners", "Observed winners"],
                rows).splitlines())
        lines.extend(self._test_lines(fairness.chi_square_test, is_chi_square=True))
        lines.append("")

        z_test = fairness.z_test
        chi_test = fairness.chi_square_test
        if not (z_test.evaluated and chi_test.evaluated):
            overall = "Insufficient data for a complete conclusion."
        elif fairness.consistent_with_randomness:
            overall = "Statistically consistent with randomness"
        else:
            overall = "Not statistically consistent with randomness"
        lines.append(f"Overall conclusion: {overall}")
        return lines

    def _test_lines(self, test, is_chi_square):
        if not test.evaluated:
            return [f"  Not evaluated: {test.note}"]
        out = []
        if is_chi_square:
            out.append(f"  Chi-square value (χ²): {test.statistic:.4f}")
            out.append(f"  Degrees of freedom: {test.degrees_of_freedom}")
        else:
            out.append(f"  Z statistic: {test.statistic:.4f}")
        out.append(f"  p-value: {test.p_value:.4f}")
        out.append(f"  Result: {self._verdict(test)}")
        return out

    @staticmethod
    def _verdict(test):
        if test.p_value is not None and test.p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return f"Not statistically consistent with randomness (p <= {SIGNIFICANCE_LEVEL})"
