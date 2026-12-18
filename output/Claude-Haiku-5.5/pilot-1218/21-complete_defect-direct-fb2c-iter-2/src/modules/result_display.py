"""Result presentation, fairness analysis and report generation."""

import math
from datetime import datetime

from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# Colors by prize position: First Prize red, Second Prize blue, Third Prize green.
POSITION_COLORS = ("\033[91m", "\033[94m", "\033[92m")

CONSISTENT_WITH_RANDOMNESS = "Statistically consistent with randomness"
NOT_CONSISTENT_WITH_RANDOMNESS = "Not statistically consistent with randomness"
SIGNIFICANCE_LEVEL = 0.05


def _department_of(employee_id):
    return str(employee_id)[:2]


def _format_employee(index, employee):
    dept = _department_of(employee["employee_id"])
    return (
        f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
        f"Dept: {dept} | Points: {employee['score']} | "
        f"Tenure: {employee['tenure']} months"
    )


def randomness_mark(p_value):
    """Automatic marking: p > 0.05 is statistically consistent with randomness."""
    if p_value > SIGNIFICANCE_LEVEL:
        return CONSISTENT_WITH_RANDOMNESS
    return NOT_CONSISTENT_WITH_RANDOMNESS


def _gammaincc_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    eps = 1e-14
    fpmin = 1e-300
    max_iter = 10000
    log_gamma_a = math.lgamma(a)

    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(max_iter):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p_value = total * math.exp(-x + a * math.log(x) - log_gamma_a)
        return max(0.0, min(1.0, 1.0 - p_value))

    # Continued fraction for Q(a, x).
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, max_iter + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    q_value = math.exp(-x + a * math.log(x) - log_gamma_a) * h
    return max(0.0, min(1.0, q_value))


def _chi_square_p_value(chi2, df):
    """Survival function of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _gammaincc_upper(df / 2.0, chi2 / 2.0)


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    REPORT_DIR = "output"
    REPORT_PREFIX = "LotteryResults"
    SIGNIFICANCE_LEVEL = SIGNIFICANCE_LEVEL

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(members) for name, members in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return

        print("\n========== Draw Results ==========")
        for position, (name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and position < len(POSITION_COLORS):
                color = POSITION_COLORS[position]
            reset = RESET_COLOR if color else ""

            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for index, employee in enumerate(winners, start=1):
                print(f"{color}  {_format_employee(index, employee)}{reset}")
            print()
        print("==================================\n")

    def _unique_winners(self):
        seen = set()
        unique = []
        for members in self._results.values():
            for employee in members:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _fairness_lines(self, employees):
        lines = ["Fairness Report", "-" * 60]
        total = len(employees)
        winners = self._unique_winners()

        if total < 2 or not winners:
            lines.append(
                "Insufficient data for the statistical tests "
                "(need at least 2 employees and 1 winner)."
            )
            return lines

        # ---- Z-test on participation points -------------------------
        all_scores = [float(employee["score"]) for employee in employees]
        mean_all = sum(all_scores) / total
        variance = sum((x - mean_all) ** 2 for x in all_scores) / (total - 1)
        sd_all = math.sqrt(variance)

        winner_scores = [float(employee["score"]) for employee in winners]
        n_winners = len(winner_scores)
        mean_winners = sum(winner_scores) / n_winners

        lines.append("Z-test: participation points of winners vs. overall mean")
        lines.append(f"  Overall population size : {total}")
        lines.append(f"  Overall mean points     : {mean_all:.4f}")
        lines.append(f"  Overall std deviation   : {sd_all:.4f} (sample estimate)")
        lines.append(f"  Number of unique winners: {n_winners}")
        lines.append(f"  Winners' mean points    : {mean_winners:.4f}")

        standard_error = sd_all / math.sqrt(n_winners)
        if standard_error == 0:
            z_stat = 0.0
            p_value_z = 1.0
        else:
            z_stat = (mean_winners - mean_all) / standard_error
            p_value_z = math.erfc(abs(z_stat) / math.sqrt(2))

        lines.append(f"  Z statistic             : {z_stat:.4f}")
        lines.append(f"  p-value (two-sided)     : {p_value_z:.4f}")
        lines.append(f"  Result                  : {randomness_mark(p_value_z)}")
        lines.append("")

        # ---- Department-wise analysis and chi-squared test -----------
        headcount = {}
        for employee in employees:
            dept = _department_of(employee["employee_id"])
            headcount[dept] = headcount.get(dept, 0) + 1
        winner_count = {}
        for employee in winners:
            dept = _department_of(employee["employee_id"])
            winner_count[dept] = winner_count.get(dept, 0) + 1

        lines.append("Department-wise analysis:")
        header = (
            f"  {'Dept':<6}{'Headcount':>10}{'Emp Share %':>13}"
            f"{'Winners':>9}{'Winner Share %':>16}{'Diff (pp)':>11}{'Win Rate %':>12}"
        )
        lines.append(header)

        chi_square = 0.0
        for dept in sorted(headcount):
            count = headcount[dept]
            won = winner_count.get(dept, 0)
            emp_share = count / total * 100
            win_share = won / n_winners * 100
            diff = win_share - emp_share
            win_rate = won / count * 100
            lines.append(
                f"  {dept:<6}{count:>10}{emp_share:>13.2f}{won:>9}"
                f"{win_share:>16.2f}{diff:>+11.2f}{win_rate:>12.2f}"
            )
            expected = n_winners * count / total
            if expected > 0:
                chi_square += (won - expected) ** 2 / expected
        lines.append("")

        df = len(headcount) - 1
        p_value_chi = _chi_square_p_value(chi_square, df)
        lines.append("Chi-square test: winner distribution by department")
        lines.append(f"  Chi-square value (χ²)   : {chi_square:.4f}")
        lines.append(f"  Degrees of freedom      : {df}")
        lines.append(f"  p-value                 : {p_value_chi:.4f}")
        if df <= 0:
            lines.append("  Result                  : Not applicable (only one department).")
        else:
            lines.append(f"  Result                  : {randomness_mark(p_value_chi)}")
        lines.append("")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report to the terminal in English."""
        print()
        print("\n".join(self._fairness_lines(employees)))
        print()

    # ------------------------------------------------------------------
    # Report generation and saving
    # ------------------------------------------------------------------
    def generate_report_content(self, employees):
        """Return the full TXT report content (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            "",
            "Draw Results",
            "-" * 60,
        ]

        if not self._results:
            lines.append("No draw results available.")
        else:
            for name, winners in self._results.items():
                lines.append(f"[{name}] ({len(winners)} winner(s))")
                if not winners:
                    lines.append("  (no winners)")
                for index, employee in enumerate(winners, start=1):
                    lines.append("  " + _format_employee(index, employee))
                lines.append("")

        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file named LotteryResults_YYYYMMDD_HHMMSS.txt.

        Returns the absolute path of the saved file.
        """
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(
            self.REPORT_DIR, self.REPORT_PREFIX, "txt"
        )
        return self._file_utils.write_text(path, content)
