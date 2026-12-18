"""Result presentation, fairness verification and report saving."""
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.statistics_utils import chi_square_test, z_test_sample_mean

RESET = "\033[0m"
PRIZE_COLORS = {0: "\033[91m", 1: "\033[94m", 2: "\033[92m"}
ALPHA = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"
RESULT_HEADER = (
    f"  {'Index':<7}{'Name':<12}{'Employee ID':<14}{'Dept':<8}"
    f"{'Points':<10}{'Tenure(m)'}"
)


def _department(employee):
    return str(employee["employee_id"])[:2]


def _conclusion(p_value):
    return CONSISTENT_TEXT if p_value > ALPHA else INCONSISTENT_TEXT


class ResultDisplay:
    """Shows draw results and generates fairness reports."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {
            name: [dict(winner) for winner in winners]
            for name, winners in results.items()
        }

    def has_results(self):
        return bool(self._results)

    def show_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results yet.")
            return
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(index, "") if use_color else ""
            reset = RESET if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            else:
                print(f"{color}{RESULT_HEADER}{reset}")
                for line in self._winner_rows(winners):
                    print(f"{color}{line}{reset}")
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "[Draw Results]",
        ]
        if not self._results:
            lines.append("No draw results.")
        for index, (name, winners) in enumerate(self._results.items(), start=1):
            lines.append("")
            lines.append(f"{name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append(RESULT_HEADER)
                lines.extend(self._winner_rows(winners))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path()
        return self._file_utils.write_text(path, content)

    def _winner_rows(self, winners):
        rows = []
        for index, winner in enumerate(winners, start=1):
            rows.append(
                f"  {index:<7}{winner['name']:<12}{winner['employee_id']:<14}"
                f"{_department(winner):<8}{winner['score']:<10}{winner['tenure']}"
            )
        return rows

    def _all_winners(self):
        return [winner for winners in self._results.values() for winner in winners]

    def _fairness_lines(self, employees):
        lines = [
            "=" * 60,
            "Lottery Fairness Report",
            "=" * 60,
            f"Total employees: {len(employees)}",
        ]
        winners = self._all_winners()
        lines.append(f"Total winning entries: {len(winners)}")

        if not employees or not winners:
            lines.append("No winners to evaluate.")
            return lines

        total = len(employees)
        winner_count = len(winners)

        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z, p_z, win_mean, pop_mean = z_test_sample_mean(winner_scores, population_scores)
        lines.extend([
            "",
            "[1] Z-test: participation points of winners vs. overall mean",
            f"  Overall mean points : {pop_mean:.4f}",
            f"  Winners mean points : {win_mean:.4f}",
            f"  Z value             : {z:.4f}",
            f"  p-value (two-sided) : {p_z:.4f}",
            f"  Conclusion          : {_conclusion(p_z)}",
        ])

        dept_total = Counter(_department(e) for e in employees)
        dept_win = Counter(_department(w) for w in winners)
        depts = sorted(dept_total)
        observed = [dept_win.get(d, 0) for d in depts]
        expected = [winner_count * dept_total[d] / total for d in depts]
        chi2, p_chi, df = chi_square_test(observed, expected)

        lines.extend([
            "",
            "[2] Chi-square test: department winner ratios vs. department proportions",
            f"  {'Dept':<8}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Expected':>10}",
        ])
        for dept in depts:
            share = dept_total[dept] / total
            lines.append(
                f"  {dept:<8}{dept_total[dept]:>10}{share:>10.2%}"
                f"{dept_win.get(dept, 0):>10}{expected[depts.index(dept)]:>10.2f}"
            )
        if df == 0:
            lines.extend([
                f"  chi-square value    : {chi2:.4f}",
                "  degrees of freedom  : 0",
                "  p-value             : N/A (only one department)",
                f"  Conclusion          : {CONSISTENT_TEXT}",
            ])
            p_chi_ok = True
        else:
            lines.extend([
                f"  chi-square value    : {chi2:.4f}",
                f"  degrees of freedom  : {df}",
                f"  p-value             : {p_chi:.4f}",
                f"  Conclusion          : {_conclusion(p_chi)}",
            ])
            p_chi_ok = p_chi > ALPHA

        overall = p_z > ALPHA and p_chi_ok
        lines.extend([
            "",
            "Overall verdict: " + (CONSISTENT_TEXT if overall else INCONSISTENT_TEXT),
            "=" * 60,
        ])
        return lines
