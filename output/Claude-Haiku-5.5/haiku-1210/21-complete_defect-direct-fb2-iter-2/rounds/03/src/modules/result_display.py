"""Result presentation, fairness analysis and report generation."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and the fairness report."""

    RESET = "\033[0m"
    COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------------
    # Result display (terminal, colored)
    # ------------------------------------------------------------------
    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        print("\n--- Draw Results ---")
        for idx, (prize, winners) in enumerate(self.results.items()):
            color = self.COLORS.get(idx, "")
            reset = self.RESET if color else ""
            print(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners drawn.{reset}")
            for i, emp in enumerate(winners, start=1):
                print(f"{color}  {i}. {self._format_row(emp)}{reset}")
            print()

    @staticmethod
    def _format_row(emp):
        dept = emp["employee_id"][:2]
        return (
            f"{emp['name']} | ID: {emp['employee_id']} | Dept: {dept} | "
            f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
        )

    # ------------------------------------------------------------------
    # Fairness report
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        lines = []
        lines.append("=" * 70)
        lines.append("Cheng Qingdao District 1 Lottery - Draw Report")
        lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 70)
        lines.append("")
        lines.append("[Draw Results]")
        if not self.results:
            lines.append("No draw results available.")
        for prize, winners in self.results.items():
            lines.append(f"{prize} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners drawn.")
            for i, emp in enumerate(winners, start=1):
                lines.append(f"  {i}. {self._format_row(emp)}")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        lines.append("")
        return "\n".join(lines)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.default_report_path()
        self.file_utils.write_text(path, content)
        return path

    def _unique_winners(self):
        seen = set()
        winners = []
        for group in self.results.values():
            for emp in group:
                key = emp["employee_id"]
                if key not in seen:
                    seen.add(key)
                    winners.append(emp)
        return winners

    def _fairness_lines(self, employees):
        lines = ["[Fairness Report]"]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners available for fairness analysis.")
            return lines

        # 1. Z-test on participation points
        lines.append("1. Participation points: winners vs overall (Z-test)")
        z_result = self._z_test(winners, employees)
        if z_result is None:
            lines.append("   Z-test cannot be computed (insufficient data).")
        else:
            mean_w, mean_all, z, p = z_result
            lines.append(f"   Mean points of winners: {mean_w:.4f}")
            lines.append(f"   Overall mean points:    {mean_all:.4f}")
            if z is None:
                lines.append("   Population standard deviation is zero; Z-test not applicable.")
            else:
                lines.append(f"   Z statistic: {z:.4f}")
                lines.append(f"   Two-sided p-value: {p:.4f}")
                if p < 0.05:
                    lines.append("   Conclusion: significant difference at alpha = 0.05.")
                else:
                    lines.append("   Conclusion: no significant difference at alpha = 0.05.")

        # 2. Department-wise winner ratios
        lines.append("")
        lines.append("2. Department winner ratios vs department proportions")
        lines.append(
            f"   {'Dept':<8}{'Headcount':>10}{'Pop. %':>10}{'Winners':>10}{'Winner %':>12}{'Diff':>10}"
        )
        pop_counts = Counter(emp["employee_id"][:2] for emp in employees)
        win_counts = Counter(emp["employee_id"][:2] for emp in winners)
        total_pop = len(employees)
        total_win = len(winners)
        for dept in sorted(pop_counts):
            pop_ratio = pop_counts[dept] / total_pop * 100
            win_ratio = win_counts.get(dept, 0) / total_win * 100
            lines.append(
                f"   {dept:<8}{pop_counts[dept]:>10}{pop_ratio:>9.2f}%"
                f"{win_counts.get(dept, 0):>10}{win_ratio:>11.2f}%"
                f"{win_ratio - pop_ratio:>+9.2f}%"
            )

        # 3. Chi-squared goodness-of-fit test on department distribution
        lines.append("")
        lines.append("3. Chi-squared test: winner department distribution vs headcount proportions")
        chi = self._chi_squared_test(winners, employees)
        if chi is None:
            lines.append("   Chi-squared test cannot be computed (fewer than 2 departments).")
        else:
            chi2, df, p_chi = chi
            lines.append(f"   Chi-squared statistic: {chi2:.4f}")
            lines.append(f"   Degrees of freedom: {df}")
            lines.append(f"   p-value: {p_chi:.4f}")
            if p_chi < 0.05:
                lines.append("   Conclusion: winner department distribution differs significantly at alpha = 0.05.")
            else:
                lines.append("   Conclusion: no significant department bias detected at alpha = 0.05.")
        return lines

    @staticmethod
    def _z_test(winners, population):
        """Z-test of winners' mean points against the population mean.

        Returns (winner_mean, population_mean, z, two_sided_p) or None.
        z is None when the population standard deviation is zero.
        """
        pop_scores = [float(e["score"]) for e in population]
        n_pop = len(pop_scores)
        win_scores = [float(e["score"]) for e in winners]
        n_win = len(win_scores)
        if n_pop < 2 or n_win == 0:
            return None

        mu = sum(pop_scores) / n_pop
        variance = sum((x - mu) ** 2 for x in pop_scores) / (n_pop - 1)
        sigma = math.sqrt(variance)
        mean_win = sum(win_scores) / n_win

        if sigma == 0:
            return mean_win, mu, None, None

        z = (mean_win - mu) / (sigma / math.sqrt(n_win))
        p_value = math.erfc(abs(z) / math.sqrt(2))
        return mean_win, mu, z, p_value

    @staticmethod
    def _chi_squared_test(winners, population):
        """Chi-squared goodness-of-fit test.

        Observed: winners per department. Expected: winners * department headcount share.
        Returns (chi2, degrees_of_freedom, p_value) or None.
        """
        pop_counts = Counter(e["employee_id"][:2] for e in population)
        win_counts = Counter(e["employee_id"][:2] for e in winners)
        total_pop = len(population)
        total_win = len(winners)
        depts = sorted(pop_counts)
        k = len(depts)
        if k < 2 or total_win == 0 or total_pop == 0:
            return None

        chi2 = 0.0
        for dept in depts:
            expected = total_win * pop_counts[dept] / total_pop
            observed = win_counts.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected

        df = k - 1
        p_value = ResultDisplay._regularized_gamma_q(df / 2.0, chi2 / 2.0)
        return chi2, df, p_value

    @staticmethod
    def _regularized_gamma_q(a, x):
        """Upper regularized incomplete gamma function Q(a, x)."""
        if x <= 0:
            return 1.0
        log_prefix = -x + a * math.log(x) - math.lgamma(a)
        eps = 1e-12
        if x < a + 1.0:
            # Series expansion for P(a, x); Q = 1 - P
            ap = a
            total = 1.0 / a
            delta = total
            for _ in range(1000):
                ap += 1.0
                delta *= x / ap
                total += delta
                if abs(delta) < abs(total) * eps:
                    break
            p = total * math.exp(log_prefix)
            return max(0.0, min(1.0, 1.0 - p))
        # Continued fraction (modified Lentz) for Q(a, x)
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
            if abs(delta - 1.0) < eps:
                break
        q = math.exp(log_prefix) * h
        return max(0.0, min(1.0, q))
