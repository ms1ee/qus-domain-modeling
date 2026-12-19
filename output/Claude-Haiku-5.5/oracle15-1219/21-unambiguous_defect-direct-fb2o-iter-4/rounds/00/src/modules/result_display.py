"""Result presentation, fairness analysis and TXT report generation."""

import datetime

from modules.employee_manager import dept_of
from modules.stat_tests import mean, one_sample_t_test, chi_square_gof
from utils.file_utils import FileUtils


ALPHA = 0.05
RESET = "\033[0m"
COLOR_RED = "\033[91m"
COLOR_BLUE = "\033[94m"
COLOR_GREEN = "\033[92m"
HEAVY = "=" * 70
LIGHT = "-" * 70


class ResultDisplay:
    """Displays draw results, fairness reports, and saves TXT reports."""

    def __init__(self):
        self._results = {}

    def set_results(self, results):
        """Store draw results: dict prize name -> list of employees (ordered by prize)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _color_for(prize_name):
        lowered = prize_name.lower()
        if "first" in lowered:
            return COLOR_RED
        if "second" in lowered:
            return COLOR_BLUE
        if "third" in lowered:
            return COLOR_GREEN
        return ""

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    @staticmethod
    def _table_header():
        return (
            f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}"
            f"{'Points':>8}{'Tenure(m)':>11}"
        )

    @staticmethod
    def _table_row(index, employee):
        return (
            f"{index:<5}{employee['name']:<14}{employee['employee_id']:<14}"
            f"{dept_of(employee['employee_id']):<6}{employee['score']:>8}"
            f"{employee['tenure']:>11}"
        )

    # ------------------------------------------------------------------ #
    # Public display functions
    # ------------------------------------------------------------------ #
    def display_results(self):
        """Print winners grouped by prize with colors per prize tier."""
        if not self._results:
            print("No draw results available. Please run the lottery first.")
            return
        for name, winners in self._results.items():
            color = self._color_for(name)
            print()
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={RESET}")
            if not winners:
                print(f"{color}(no winners drawn){RESET}")
                continue
            print(f"{color}{self._table_header()}{RESET}")
            for i, w in enumerate(winners, start=1):
                print(f"{color}{self._table_row(i, w)}{RESET}")

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        lines, _ = self._build_fairness(employees)
        print()
        for line in lines:
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report content (draw results + fairness report)."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            HEAVY,
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            f"Employees in pool: {len(employees)}",
            HEAVY,
            "",
            "DRAW RESULTS",
            LIGHT,
        ]
        if not self._results:
            lines.append("(no draw results)")
        for name, winners in self._results.items():
            lines.append(f"{name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners drawn)")
            else:
                lines.append("  " + self._table_header())
                for i, w in enumerate(winners, start=1):
                    lines.append("  " + self._table_row(i, w))
            lines.append("")

        fairness_lines, _ = self._build_fairness(employees)
        lines.extend(fairness_lines)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report to output/ with a timestamped name; return its path."""
        content = self.generate_report_content(employees)
        return FileUtils().save_timestamped_text(
            content, directory=FileUtils.DEFAULT_OUTPUT_DIR, prefix="lottery_report"
        )

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _build_fairness(self, employees):
        """Build fairness report lines. Returns (lines, overall_ok or None)."""
        lines = [HEAVY, "FAIRNESS REPORT", HEAVY]
        if not employees:
            lines.append("No employee data available for analysis.")
            return lines, None
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to analyze.")
            return lines, None

        total_pop = len(employees)
        pop_scores = [float(e["score"]) for e in employees]
        win_scores = [float(w["score"]) for w in winners]
        pop_mean = mean(pop_scores)
        win_mean = mean(win_scores)

        lines.append(f"Employees in pool : {total_pop}")
        lines.append(f"Unique winners    : {len(winners)}")
        lines.append("")

        lines.append("[1] Participation points: winners vs. overall mean")
        lines.append(f"    Overall mean : {pop_mean:.2f}")
        lines.append(f"    Winners mean : {win_mean:.2f}")
        if len(winners) >= 2:
            t, df, p = one_sample_t_test(win_scores, pop_mean)
            points_ok = p >= ALPHA
            lines.append(
                f"    Test         : one-sample t-test, t = {t:.4f}, df = {df}, p = {p:.4f}"
            )
        else:
            points_ok = True
            lines.append("    Test         : skipped (at least 2 winners are required)")
        assessment = (
            "consistent with overall mean"
            if points_ok
            else "differs significantly from overall mean"
        )
        lines.append(f"    Assessment   : {assessment}")
        lines.append("")

        lines.append("[2] Department winner ratios vs. department proportions")
        pop_counts = {}
        for e in employees:
            d = dept_of(e["employee_id"])
            pop_counts[d] = pop_counts.get(d, 0) + 1
        win_counts = {}
        for w in winners:
            d = dept_of(w["employee_id"])
            win_counts[d] = win_counts.get(d, 0) + 1

        lines.append(
            f"    {'Dept':<6}{'Pop':>10}{'Pop %':>10}{'Winners':>10}{'Win %':>10}{'Expected':>12}"
        )
        observed = []
        expected = []
        small_expected = False
        for d in sorted(pop_counts):
            pop_c = pop_counts[d]
            share = pop_c / total_pop
            w_c = win_counts.get(d, 0)
            win_share = w_c / len(winners)
            exp = share * len(winners)
            observed.append(float(w_c))
            expected.append(exp)
            if exp < 5:
                small_expected = True
            lines.append(
                f"    {d:<6}{pop_c:>10}{share * 100:>9.2f}%{w_c:>10}"
                f"{win_share * 100:>9.2f}%{exp:>12.2f}"
            )

        if len(pop_counts) >= 2:
            chi2, df, p = chi_square_gof(observed, expected)
            dept_ok = p >= ALPHA
            lines.append(
                f"    Test: chi-square goodness-of-fit, chi2 = {chi2:.4f}, df = {df}, p = {p:.4f}"
            )
        else:
            dept_ok = True
            lines.append("    Test: skipped (at least 2 departments are required)")
        if small_expected:
            lines.append(
                "    Note: some expected counts are below 5; the chi-square approximation is approximate."
            )
        lines.append("")

        overall_ok = points_ok and dept_ok
        lines.append("[3] Verdict")
        if overall_ok:
            lines.append(
                "    RESULT: REASONABLE - no statistically significant deviation detected (alpha = 0.05)."
            )
        else:
            lines.append(
                "    RESULT: NOTE - statistically significant deviation detected (alpha = 0.05)."
            )
            lines.append(
                "    Points- or tenure-weighted prizes favour certain groups by design; please review the draw rules."
            )
        lines.append(HEAVY)
        return lines, overall_ok
