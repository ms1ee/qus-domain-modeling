"""Result presentation, fairness analysis and report generation."""

import math
from datetime import datetime

from utils.file_utils import FileUtils

RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.results = {}

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------ draw results
    def display_results(self):
        """Print results grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        print(self._format_results(colored=True))

    def _format_results(self, colored):
        lines = []
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else ""
            reset = RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
            for position, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}{position:>4}. {emp['name']:<12} ID: {emp['employee_id']:<10} "
                    f"Dept: {emp['employee_id'][:2]:<4} Points: {emp['score']:<6} "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    # ---------------------------------------------------------------- fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._format_fairness(employees))

    def generate_report_content(self, employees):
        """Return the full TXT report content (draw results + fairness)."""
        lines = [
            "=" * 60,
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            "",
            "[Draw Results]",
        ]
        if self.results:
            lines.append(self._format_results(colored=False))
        else:
            lines.append("No draw results.")
        lines.append("")
        lines.append(self._format_fairness(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        path = self.file_utils.build_output_path("lottery_report")
        content = self.generate_report_content(employees)
        return self.file_utils.write_text_file(path, content)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _format_fairness(self, employees):
        total = len(employees)
        winners = self._unique_winners()
        lines = [
            "[Fairness Report]",
            f"Total employees: {total}",
            f"Total unique winners: {len(winners)}",
            "",
            "1. Participation points: Z-test (prize winners vs. overall mean)",
        ]

        z_p = None
        if total == 0:
            lines.append("   No employee data; test not performed.")
        elif not winners:
            lines.append("   No winners; test not performed.")
        else:
            result = self._z_test(
                [emp["score"] for emp in employees],
                [emp["score"] for emp in winners],
            )
            lines.append(f"   Overall mean points: {result['mean_all']:.4f}")
            lines.append(f"   Winners' mean points: {result['mean_winners']:.4f}")
            if result["z"] is None:
                lines.append("   Standard deviation is zero; Z-test not applicable.")
            else:
                z_p = result["p"]
                lines.append(f"   Z statistic: {result['z']:.4f}")
                lines.append(f"   Two-tailed p-value: {z_p:.4f}")
                lines.append(
                    "   Conclusion: " + self._verdict_text(z_p, "winners' points")
                )

        lines.append("")
        lines.append("2. Department representation (chi-squared goodness-of-fit test)")
        lines.append(
            f"   {'Dept':<6}{'Headcount':>10}{'Share':>10}{'Winners':>10}"
            f"{'Win ratio':>12}{'Difference':>12}"
        )

        counts = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            counts.setdefault(dept, [0, 0])[0] += 1
        for emp in winners:
            dept = emp["employee_id"][:2]
            counts.setdefault(dept, [0, 0])[1] += 1

        for dept in sorted(counts):
            headcount, win_count = counts[dept]
            share = headcount / total if total else 0.0
            win_ratio = win_count / len(winners) if winners else 0.0
            difference = win_ratio - share
            lines.append(
                f"   {dept:<6}{headcount:>10}{share * 100:>9.2f}%{win_count:>10}"
                f"{win_ratio * 100:>11.2f}%{difference * 100:>+11.2f}%"
            )
        lines.append(
            "   Win ratio = department winners / total unique winners; "
            "Difference = win ratio - headcount share."
        )

        chi_p = None
        if total == 0 or not winners:
            lines.append("   Chi-squared test not performed (no winners).")
        else:
            chi = self._chi_squared_test(counts, total, len(winners))
            if chi["statistic"] is None:
                lines.append("   Chi-squared test not applicable (only one department).")
            else:
                chi_p = chi["p"]
                lines.append(f"   Chi-squared statistic: {chi['statistic']:.4f}")
                lines.append(f"   Degrees of freedom: {chi['df']}")
                lines.append(f"   p-value: {chi_p:.4f}")
                lines.append(
                    "   Conclusion: " + self._verdict_text(chi_p, "department win ratios")
                )

        lines.append("")
        lines.append("3. Automatic randomness check")
        p_values = [p for p in (z_p, chi_p) if p is not None]
        if not p_values:
            lines.append("   Result: NOT EVALUATED (insufficient data).")
        elif all(p >= SIGNIFICANCE_LEVEL for p in p_values):
            lines.append(
                f"   Result: PASS (all tests p >= {SIGNIFICANCE_LEVEL}); "
                "no evidence against randomness/fairness."
            )
        else:
            lines.append(
                f"   Result: REVIEW (a test has p < {SIGNIFICANCE_LEVEL}); "
                "review the weighting rules and draw process."
            )
        return "\n".join(lines)

    @staticmethod
    def _verdict_text(p_value, subject):
        if p_value >= SIGNIFICANCE_LEVEL:
            return (
                f"No significant difference (p >= {SIGNIFICANCE_LEVEL}); "
                f"{subject} are consistent with expectations."
            )
        return (
            f"Significant difference (p < {SIGNIFICANCE_LEVEL}); "
            f"{subject} deviate from expectations."
        )

    @staticmethod
    def _z_test(all_scores, winner_scores):
        """Z-test of winners' mean points against the overall mean.

        Standard deviation is the population standard deviation of all
        employees. z = (winners_mean - overall_mean) / (sigma / sqrt(m)).
        Two-tailed p-value = 2 * (1 - Phi(|z|)) = erfc(|z| / sqrt(2)).
        """
        n = len(all_scores)
        m = len(winner_scores)
        mean_all = sum(all_scores) / n
        mean_winners = sum(winner_scores) / m

        variance = sum((x - mean_all) ** 2 for x in all_scores) / n
        sd = math.sqrt(variance)

        if sd == 0:
            return {"mean_all": mean_all, "mean_winners": mean_winners, "z": None, "p": None}

        z = (mean_winners - mean_all) / (sd / math.sqrt(m))
        p_value = math.erfc(abs(z) / math.sqrt(2))
        return {"mean_all": mean_all, "mean_winners": mean_winners, "z": z, "p": p_value}

    @staticmethod
    def _chi_squared_test(counts, total, winner_total):
        """Chi-squared goodness-of-fit: observed winners vs. expected by headcount share.

        Expected winners in department d = winner_total * headcount_d / total.
        df = number of departments - 1.
        """
        depts = sorted(counts)
        k = len(depts)
        if k < 2:
            return {"statistic": None, "df": 0, "p": None}

        chi2 = 0.0
        for dept in depts:
            headcount, observed = counts[dept]
            expected = winner_total * headcount / total
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected

        df = k - 1
        p_value = ResultDisplay._chi2_sf(chi2, df)
        return {"statistic": chi2, "df": df, "p": p_value}

    @staticmethod
    def _chi2_sf(x, df):
        """Survival function (upper tail) of the chi-squared distribution."""
        if x <= 0:
            return 1.0
        return ResultDisplay._gammainc_upper_regularized(df / 2.0, x / 2.0)

    @staticmethod
    def _gammainc_upper_regularized(a, x):
        """Regularized upper incomplete gamma Q(a, x)."""
        eps = 3.0e-14
        fpmin = 1.0e-300
        max_iter = 10000
        log_prefactor = -x + a * math.log(x) - math.lgamma(a)

        if x < a + 1.0:
            # Series for P(a, x); Q = 1 - P
            ap = a
            total = 1.0 / a
            delta = total
            for _ in range(max_iter):
                ap += 1.0
                delta *= x / ap
                total += delta
                if abs(delta) < abs(total) * eps:
                    break
            p_value = total * math.exp(log_prefactor)
            return max(0.0, min(1.0, 1.0 - p_value))

        # Continued fraction (modified Lentz) for Q(a, x)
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
        return max(0.0, min(1.0, math.exp(log_prefactor) * h))
