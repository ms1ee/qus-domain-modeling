"""Result presentation, fairness reporting and TXT export."""
from collections import Counter
from datetime import datetime

from modules.employee_list import get_department_code
from modules.statistics_utils import chi_square_test, z_test_mean
from utils.file_utils import FileUtils

ALPHA = 0.05
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
RESET_COLOR = "\033[0m"
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness"
NOT_APPLICABLE_TEXT = "Not applicable (insufficient data)"


def _verdict(p_value):
    return CONSISTENT_TEXT if p_value > ALPHA else INCONSISTENT_TEXT


class ResultDisplay:
    """Displays draw results and fairness reports, and exports them to TXT."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}
        self._draw_time = None

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}
        self._draw_time = datetime.now()

    def has_results(self):
        return len(self._results) > 0

    def display_results(self, use_color=True):
        print(self._format_results(use_color=use_color))

    def display_fairness_report(self, employees):
        """Print the fairness report in English. employees: the full employee list."""
        print(self._format_fairness(employees))

    def generate_report_content(self, employees):
        """Plain text content of the TXT result file."""
        return (
            self._format_results(use_color=False)
            + "\n\n"
            + self._format_fairness(employees)
            + "\n"
        )

    def save_report(self, employees):
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt. Returns its path."""
        content = self.generate_report_content(employees)
        file_name = self._file_utils.build_result_file_name(datetime.now())
        return self._file_utils.write_text(file_name, content)

    def _format_results(self, use_color=True):
        lines = ["=== Lottery Results ==="]
        if self._draw_time is not None:
            lines.append("Draw executed at: " + self._draw_time.strftime("%Y-%m-%d %H:%M:%S"))
        if not self._results:
            lines.append("No draw results available.")
            return "\n".join(lines)
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            colorize = use_color and bool(color)
            lines.append("")
            header = "[{0}] - {1} winner(s)".format(prize_name, len(winners))
            if colorize:
                header = color + header + RESET_COLOR
            lines.append(header)
            if not winners:
                lines.append("  (no winners)")
                continue
            columns = "  {0:>4}  {1:<12} {2:<14} {3:<6} {4:>8} {5:>10}".format(
                "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(m)"
            )
            lines.append(columns)
            for index, winner in enumerate(winners, start=1):
                row = "  {0:>4}  {1:<12} {2:<14} {3:<6} {4:>8} {5:>10}".format(
                    index,
                    winner["name"],
                    winner["employee_id"],
                    get_department_code(winner["employee_id"]),
                    winner["score"],
                    winner["tenure"],
                )
                if colorize:
                    row = color + row + RESET_COLOR
                lines.append(row)
        return "\n".join(lines)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _format_fairness(self, employees):
        winners = self._unique_winners()
        lines = [
            "=== Fairness Report ===",
            "Generated at: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Employees: {0}    Unique winners: {1}".format(len(employees), len(winners)),
        ]
        if not employees or not winners:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)

        lines.append("")
        lines.append("1. Z-test: mean participation points of winners vs. overall mean")
        z_result = z_test_mean(
            [w["score"] for w in winners],
            [e["score"] for e in employees],
        )
        p_values = []
        if z_result is None:
            lines.append("   " + NOT_APPLICABLE_TEXT)
        else:
            p_values.append(z_result["p_value"])
            lines.append("   Overall mean points: {0:.4f}".format(z_result["population_mean"]))
            lines.append("   Winners' mean points: {0:.4f}".format(z_result["sample_mean"]))
            lines.append("   Z = {0:.4f}, p-value = {1:.4f}".format(z_result["statistic"], z_result["p_value"]))
            lines.append("   Result: " + _verdict(z_result["p_value"]))

        lines.append("")
        lines.append("2. Chi-square test: department winner ratios vs. department proportions")
        headcount = Counter(get_department_code(e["employee_id"]) for e in employees)
        observed = Counter(get_department_code(w["employee_id"]) for w in winners)
        chi_result = chi_square_test(observed, headcount)
        if chi_result is None:
            lines.append("   " + NOT_APPLICABLE_TEXT)
        else:
            p_values.append(chi_result["p_value"])
            total_hc = sum(headcount.values())
            total_win = sum(observed.get(d, 0) for d in headcount)
            lines.append("   Dept  Headcount  Headcount%  Expected  Winners  Winner%")
            for dept in sorted(headcount):
                hc = headcount[dept]
                won = observed.get(dept, 0)
                lines.append("   {0:<5} {1:>9} {2:>10.2f}% {3:>9.2f} {4:>8} {5:>7.2f}%".format(
                    dept,
                    hc,
                    hc / total_hc * 100,
                    chi_result["expected"][dept],
                    won,
                    won / total_win * 100 if total_win else 0.0,
                ))
            lines.append("   chi2 = {0:.4f}, df = {1}, p-value = {2:.4f}".format(
                chi_result["statistic"], chi_result["df"], chi_result["p_value"]
            ))
            lines.append("   Result: " + _verdict(chi_result["p_value"]))

        lines.append("")
        if not p_values:
            overall = NOT_APPLICABLE_TEXT
        elif all(p > ALPHA for p in p_values):
            overall = CONSISTENT_TEXT
        else:
            overall = INCONSISTENT_TEXT
        lines.append("Overall conclusion: " + overall)
        return "\n".join(lines)
