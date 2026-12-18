"""Result presentation, fairness verification and report export."""

import math
from datetime import datetime

from utils.file_utils import FileUtils
from utils.formatter import format_table


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p_value = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - p_value))
    # Continued fraction (Lentz's method) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    q_value = math.exp(-x + a * math.log(x) - gln) * h
    return max(0.0, min(1.0, q_value))


def _chi2_sf(statistic, df):
    """Survival function (upper-tail p-value) of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _gammaincc(df / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves TXT reports."""

    RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default.
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
    ALPHA = 0.05
    # Reports are saved in the current working directory.
    REPORT_DIR = "."
    REPORT_PREFIX = "lottery_result"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors for the top three prizes."""
        if not self._results:
            print("No draw results yet.")
            return
        print("\n===== Draw Results =====")
        for index, (name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""
            print(f"{color}--- {name} ({len(winners)} winner(s)) ---{self.RESET}")
            if not winners:
                print("  (no winners)")
                continue
            rows = [
                (
                    position,
                    emp["name"],
                    emp["employee_id"],
                    emp["employee_id"][:2],
                    emp["score"],
                    emp["tenure"],
                )
                for position, emp in enumerate(winners, start=1)
            ]
            table = format_table(
                ["No.", "Name", "Employee ID", "Dept", "Points", "Tenure(months)"], rows
            )
            if color:
                table = "\n".join(f"{color}{line}{self.RESET}" for line in table.splitlines())
            print(table)
        print("========================")

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print()
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results.")
        for name, winners in self._results.items():
            lines.append(f"[{name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for position, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {emp['name']} | {emp['employee_id']} | "
                    f"Dept {emp['employee_id'][:2]} | Points {emp['score']} | "
                    f"Tenure {emp['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report as lottery_result_YYYYMMDD_HHMMSS.txt.

        The file is written to the current working directory.
        Returns the absolute file path.
        """
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(self.REPORT_PREFIX, self.REPORT_DIR)
        return self._file_utils.write_text_file(path, content)

    def _fairness_lines(self, employees):
        if not employees:
            return ["No employee data available for the fairness report."]

        lines = ["=== Fairness Report ==="]
        population = len(employees)
        pop_mean = sum(emp["score"] for emp in employees) / population
        pop_sd = math.sqrt(
            sum((emp["score"] - pop_mean) ** 2 for emp in employees) / population
        )
        lines.append(f"Population size: {population}")
        lines.append(f"Overall mean participation points: {pop_mean:.4f}")
        lines.append(f"Population std. dev. of points: {pop_sd:.4f}")

        winners = [win for group in self._results.values() for win in group]
        if not winners:
            lines.append("No winners recorded; Z-test and chi-squared test skipped.")
            lines.append("Randomness Automatic Marking: NOT EVALUATED (no winners).")
            return lines

        n = len(winners)
        win_mean = sum(win["score"] for win in winners) / n
        lines.append(f"Winner records: {n}")
        lines.append(f"Winner mean participation points: {win_mean:.4f}")

        # Z-test: winners' mean points vs. overall mean (two-sided).
        lines.append("")
        lines.append("--- Z-test (mean participation points) ---")
        if pop_sd == 0:
            z_stat = 0.0
            z_p = 1.0
            lines.append("Population points have zero variance; Z-test is not informative.")
        else:
            z_stat = (win_mean - pop_mean) / (pop_sd / math.sqrt(n))
            z_p = math.erfc(abs(z_stat) / math.sqrt(2))
        lines.append("Test: one-sample Z-test (winner mean vs. overall mean).")
        lines.append(f"Z-statistic: {z_stat:.4f}")
        lines.append(f"P-value (two-sided): {z_p:.4f}")
        lines.append(self._conclusion(z_p, "winners' mean points"))

        # Department analysis and chi-squared goodness-of-fit test.
        pop_counts = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            pop_counts[dept] = pop_counts.get(dept, 0) + 1
        win_counts = {}
        for win in winners:
            dept = win["employee_id"][:2]
            win_counts[dept] = win_counts.get(dept, 0) + 1

        chi_stat = 0.0
        for dept in pop_counts:
            expected = n * pop_counts[dept] / population
            observed = win_counts.get(dept, 0)
            chi_stat += (observed - expected) ** 2 / expected
        df = len(pop_counts) - 1
        chi_p = _chi2_sf(chi_stat, df) if df > 0 else 1.0

        lines.append("")
        lines.append("--- Chi-squared test (department winner distribution) ---")
        lines.append("Test: chi-squared goodness of fit (winners vs. headcount proportions).")
        lines.append(f"Degrees of freedom: {df}")
        lines.append(f"Chi-squared statistic: {chi_stat:.4f}")
        lines.append(f"P-value: {chi_p:.4f}")
        lines.append(self._conclusion(chi_p, "winner department distribution"))

        lines.append("")
        lines.append("Department analysis (winner share vs. headcount share):")
        rows = []
        for dept in sorted(pop_counts):
            pop_ratio = pop_counts[dept] / population
            win_count = win_counts.get(dept, 0)
            win_ratio = win_count / n
            rows.append(
                (
                    dept,
                    pop_counts[dept],
                    f"{pop_ratio * 100:.2f}%",
                    win_count,
                    f"{win_ratio * 100:.2f}%",
                    f"{(win_ratio - pop_ratio) * 100:+.2f}%",
                )
            )
        lines.append(
            format_table(
                ["Dept", "Headcount", "Headcount %", "Winners", "Winner %", "Difference"],
                rows,
            )
        )

        # Randomness Automatic Marking.
        lines.append("")
        lines.append("=== Randomness Automatic Marking ===")
        lines.append(f"Z-test p-value: {z_p:.4f} ({'pass' if z_p >= self.ALPHA else 'fail'})")
        lines.append(f"Chi-squared p-value: {chi_p:.4f} ({'pass' if chi_p >= self.ALPHA else 'fail'})")
        score = round(50.0 * min(z_p, 1.0) + 50.0 * min(chi_p, 1.0), 2)
        if score >= 80:
            grade = "A"
        elif score >= 60:
            grade = "B"
        elif score >= 40:
            grade = "C"
        else:
            grade = "D"
        lines.append(f"Randomness score: {score:.2f}/100")
        lines.append(f"Grade: {grade}")
        verdict = "PASS" if (z_p >= self.ALPHA and chi_p >= self.ALPHA) else "FAIL"
        lines.append(f"Randomness verdict: {verdict} (alpha = {self.ALPHA})")
        return lines

    def _conclusion(self, p_value, subject):
        if p_value < self.ALPHA:
            return (
                f"Conclusion: {subject} differ significantly from expectation "
                f"(alpha = {self.ALPHA})."
            )
        return (
            f"Conclusion: no significant difference in {subject} from expectation "
            f"(alpha = {self.ALPHA})."
        )
