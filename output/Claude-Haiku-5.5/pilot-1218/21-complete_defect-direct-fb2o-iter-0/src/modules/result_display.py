"""Result presentation, fairness verification and report generation."""

import math
import statistics
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.console import colorize, format_table, print_table
from utils.file_utils import FileUtils


PRIZE_COLORS = ["red", "blue", "green"]  # First, Second, Third; others default


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_p_value(statistic, df):
    """Upper-tail p-value of the chi-squared distribution."""
    return _regularized_gamma_q(df / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results, fairness analysis, and saves TXT reports."""

    SIGNIFICANCE_LEVEL = 0.05
    TABLE_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]
    RESULT_FILE_PREFIX = "lottery_result"

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        self.results = {
            name: [dict(w) for w in winners]
            for name, winners in (results or {}).items()
        }

    def has_results(self):
        return bool(self.results)

    def _all_winners(self):
        return [w for winners in self.results.values() for w in winners]

    def _winner_rows(self, winners):
        return [
            [i, w["name"], w["employee_id"], get_department(w["employee_id"]),
             w["score"], w["tenure"]]
            for i, w in enumerate(winners, start=1)
        ]

    # ------------------------------------------------------------------ #
    # Draw results view
    # ------------------------------------------------------------------ #
    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for idx, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[idx] if idx < len(PRIZE_COLORS) else None
            print(colorize(f"\n== {prize_name} ({len(winners)} winner(s)) ==", color))
            if not winners:
                print(colorize("  No winners (draw terminated or no eligible candidates).", color))
                continue
            print_table(self.TABLE_HEADERS, self._winner_rows(winners), color=color)

    # ------------------------------------------------------------------ #
    # Fairness metrics
    # ------------------------------------------------------------------ #
    def _verdict(self, p_value):
        if p_value is None:
            return "N/A"
        return "PASS" if p_value >= self.SIGNIFICANCE_LEVEL else "FAIL"

    def compute_fairness_metrics(self, employees):
        """Compute Z-test (points) and chi-squared test (departments) results."""
        metrics = {
            "winner_count": 0,
            "population_mean": None,
            "population_sd": None,
            "winner_mean": None,
            "z_stat": None,
            "z_p": None,
            "dept_rows": [],
            "chi2_stat": None,
            "chi2_df": None,
            "chi2_p": None,
        }
        if not employees:
            return metrics

        total = len(employees)
        population_scores = [float(e["score"]) for e in employees]
        population_mean = statistics.fmean(population_scores)
        population_sd = statistics.pstdev(population_scores)
        metrics["population_mean"] = population_mean
        metrics["population_sd"] = population_sd

        winners = self._all_winners()
        n = len(winners)
        metrics["winner_count"] = n
        if n == 0:
            return metrics

        # Z-test on participation points
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores)
        metrics["winner_mean"] = winner_mean
        if population_sd > 0:
            z = (winner_mean - population_mean) / (population_sd / math.sqrt(n))
            metrics["z_stat"] = z
            metrics["z_p"] = math.erfc(abs(z) / math.sqrt(2))  # two-tailed

        # Chi-squared goodness-of-fit test on department representation
        population_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        dept_rows = []
        chi2 = 0.0
        for dept in sorted(set(population_counts) | set(winner_counts)):
            pop_count = population_counts.get(dept, 0)
            win_count = winner_counts.get(dept, 0)
            share = pop_count / total
            expected = n * share
            dept_rows.append((dept, pop_count, share, win_count, expected))
            if expected > 0:
                chi2 += (win_count - expected) ** 2 / expected
        metrics["dept_rows"] = dept_rows
        k = len(dept_rows)
        if k >= 2:
            df = k - 1
            metrics["chi2_stat"] = chi2
            metrics["chi2_df"] = df
            metrics["chi2_p"] = chi_square_p_value(chi2, df)
        return metrics

    def get_randomness_verdict(self, employees):
        """
        Automatic marking of randomness.

        Returns "PASS" if every applicable test (Z-test on points, chi-squared
        on departments) has p >= significance level, "FAIL" if any applicable
        test rejects, and "N/A" if no test is applicable.
        """
        m = self.compute_fairness_metrics(employees)
        verdicts = []
        if m["winner_count"] > 0 and m["z_p"] is not None:
            verdicts.append(self._verdict(m["z_p"]))
        if m["winner_count"] > 0 and m["chi2_p"] is not None:
            verdicts.append(self._verdict(m["chi2_p"]))
        if not verdicts:
            return "N/A"
        return "PASS" if all(v == "PASS" for v in verdicts) else "FAIL"

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def _fairness_lines(self, employees):
        lines = ["=" * 64, "FAIRNESS REPORT", "=" * 64]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines

        m = self.compute_fairness_metrics(employees)
        total = len(employees)
        lines.append(
            f"Overall participation points: mean = {m['population_mean']:.4f}, "
            f"std = {m['population_sd']:.4f}, n = {total}"
        )
        lines.append(f"Significance level: alpha = {self.SIGNIFICANCE_LEVEL}")
        lines.append("")

        # 1. Z-test
        lines.append("1. Participation points Z-test (prize winners vs. overall mean)")
        if m["winner_count"] == 0:
            lines.append("   No winners recorded; Z-test not applicable.")
            z_verdict = "N/A"
        elif m["z_p"] is None:
            lines.append("   All employees have identical points; Z-test not applicable.")
            z_verdict = "N/A"
        else:
            lines.append(
                f"   Winner records: n = {m['winner_count']}, "
                f"mean points = {m['winner_mean']:.4f}"
            )
            lines.append(f"   Z statistic = {m['z_stat']:.4f}")
            lines.append(f"   p-value (two-tailed) = {m['z_p']:.4f}")
            z_verdict = self._verdict(m["z_p"])
            if z_verdict == "PASS":
                lines.append(
                    "   Conclusion: no statistically significant difference in points "
                    f"(p >= {self.SIGNIFICANCE_LEVEL})."
                )
            else:
                lines.append(
                    "   Conclusion: winners' mean points differ significantly from the "
                    f"overall mean (p < {self.SIGNIFICANCE_LEVEL})."
                )
        lines.append(f"   Verdict: {z_verdict}")
        lines.append("")

        # 2. Chi-squared test on departments
        lines.append("2. Department representation chi-squared goodness-of-fit test")
        if m["winner_count"] == 0:
            lines.append("   No winners recorded; chi-squared test not applicable.")
            chi_verdict = "N/A"
        elif m["chi2_p"] is None:
            lines.append("   Only one department present; chi-squared test not applicable.")
            chi_verdict = "N/A"
        else:
            lines.append(f"   Degrees of freedom = {m['chi2_df']}")
            lines.append(f"   Chi-squared statistic = {m['chi2_stat']:.4f}")
            lines.append(f"   p-value = {m['chi2_p']:.4f}")
            chi_verdict = self._verdict(m["chi2_p"])
            if chi_verdict == "PASS":
                lines.append(
                    "   Conclusion: winner distribution across departments is consistent "
                    "with headcount proportions."
                )
            else:
                lines.append(
                    "   Conclusion: winner distribution deviates significantly from "
                    "department proportions."
                )
            lines.append(
                "   Note: the chi-squared approximation is most reliable when every "
                "expected count is at least 5."
            )
        lines.append(f"   Verdict: {chi_verdict}")
        lines.append("")

        if m["winner_count"] > 0:
            rows = []
            for dept, pop_count, share, win_count, expected in m["dept_rows"]:
                win_ratio = win_count / m["winner_count"] * 100
                rows.append([
                    dept,
                    pop_count,
                    f"{share * 100:.2f}%",
                    f"{expected:.2f}",
                    win_count,
                    f"{win_ratio:.2f}%",
                    f"{win_ratio - share * 100:+.2f} pp",
                ])
            table_lines = format_table(
                ["Dept", "Headcount", "Headcount %", "Expected", "Winners", "Winner %", "Difference"],
                rows,
            )
            lines.append("   Department table:")
            lines.extend("   " + line for line in table_lines)
            lines.append("")

        # 3. Automatic randomness marking
        overall = self.get_randomness_verdict(employees)
        lines.append("3. Automatic randomness marking")
        lines.append(f"   Z-test verdict: {z_verdict}")
        lines.append(f"   Chi-squared verdict: {chi_verdict}")
        lines.append(f"   Overall randomness verdict: {overall}")
        lines.append("=" * 64)
        return lines

    # ------------------------------------------------------------------ #
    # Report generation and saving
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=" * 64,
            "DRAW RESULTS",
            "=" * 64,
        ]
        if not self.results:
            lines.append("No draw results available.")
        else:
            for idx, (prize_name, winners) in enumerate(self.results.items(), start=1):
                lines.append("")
                lines.append(f"[{idx}] {prize_name} - {len(winners)} winner(s)")
                if not winners:
                    lines.append("   No winners (draw terminated or no eligible candidates).")
                    continue
                table_lines = format_table(self.TABLE_HEADERS, self._winner_rows(winners))
                lines.extend("   " + line for line in table_lines)
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.make_output_path(self.RESULT_FILE_PREFIX)
        return self.file_utils.write_text(path, content)
