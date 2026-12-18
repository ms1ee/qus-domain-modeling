"""Result presentation, fairness verification and report export."""

import math
import os

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    COLOR_CODES = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
    RESET = "\033[0m"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = None

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        if results is None:
            self._results = None
        else:
            self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color=True):
        """Print draw results grouped by prize with colored headings."""
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English. employees: the full list."""
        for line in self._fairness_lines(employees):
            print(line)

    def mark_randomness(self, employees):
        """Automatically mark the lottery randomness.

        Returns "PASS" if neither the Z-test (winners' mean points vs. overall mean)
        nor the chi-squared test (department winner distribution vs. department
        proportions) rejects the null hypothesis at the significance level,
        "FAIL" if either rejects it, and "N/A" if the tests cannot be computed.
        """
        winners = self._unique_winners()
        if not self._results or not employees or not winners:
            return "N/A"
        z_stats = self._z_test(employees, winners)
        chi = self._chi_squared_test(employees, winners)
        p_values = []
        if z_stats is not None and z_stats["p"] is not None:
            p_values.append(z_stats["p"])
        if chi is not None and chi["p"] is not None:
            p_values.append(chi["p"])
        if not p_values:
            return "N/A"
        if any(p < self.SIGNIFICANCE_LEVEL for p in p_values):
            return "FAIL"
        return "PASS"

    def generate_report_content(self, employees):
        """Return the text content of the TXT report file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {self._file_utils.now_text()}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the draw results and fairness report as a TXT file.

        File name format: lottery_result_YYYYMMDD_HHMMSS.txt (current directory).
        If that name already exists, _1, _2, ... is appended before the extension
        so that earlier reports are never overwritten.
        Returns the absolute path of the file.
        """
        content = self.generate_report_content(employees)
        base = f"lottery_result_{self._file_utils.timestamp()}"
        filename = f"{base}.txt"
        counter = 1
        while os.path.exists(filename):
            filename = f"{base}_{counter}.txt"
            counter += 1
        return self._file_utils.write_text(filename, content)

    def _result_lines(self, use_color):
        if not self._results:
            return ["No draw results available."]

        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and index < len(self.COLOR_CODES):
                color = self.COLOR_CODES[index]
            reset = self.RESET if color else ""

            lines.append(f"{color}--- {prize_name} ({len(winners)}) ---{reset}")
            if not winners:
                lines.append("  (no winners)")
                continue
            lines.append(
                f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}"
                f"{'Points':<8}{'Tenure(m)'}"
            )
            for number, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {number:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                    f"{self._department(emp['employee_id']):<6}{emp['score']:<8}"
                    f"{emp['tenure']}{reset}"
                )
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not self._results:
            lines.append("No draw results available. Fairness report cannot be generated.")
            return lines
        if not employees:
            lines.append("No employees available. Fairness report cannot be generated.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners were drawn. Fairness report cannot be generated.")
            return lines

        lines.append("1. Participation points: winners vs. overall (Z-test)")
        stats = self._z_test(employees, winners)
        if stats is None:
            lines.append("   Not enough data to compute the Z-test (need at least 2 employees).")
        else:
            lines.append(f"   Overall mean points : {stats['overall_mean']:.4f}")
            lines.append(f"   Winners mean points : {stats['winner_mean']:.4f} (n={stats['n']})")
            if stats["z"] is None:
                lines.append("   Standard deviation of points is zero; Z-test is not applicable.")
            else:
                lines.append(f"   Z statistic         : {stats['z']:.4f}")
                lines.append(f"   Two-sided p-value   : {stats['p']:.4f}")
                lines.append(f"   Conclusion          : {self._conclusion(stats['p'])}")

        lines.append("")
        lines.append("2. Department winner ratios vs. department proportions")
        headcount = {}
        for emp in employees:
            dept = self._department(emp["employee_id"])
            headcount[dept] = headcount.get(dept, 0) + 1
        winner_count = {}
        for emp in winners:
            dept = self._department(emp["employee_id"])
            winner_count[dept] = winner_count.get(dept, 0) + 1

        lines.append(
            f"   {'Dept':<6}{'Headcount':<11}{'Headcount %':<13}"
            f"{'Winners':<9}{'Winner %':<11}{'Difference'}"
        )
        total_people = len(employees)
        total_winners = len(winners)
        for dept in sorted(headcount):
            people_share = headcount[dept] / total_people * 100
            won = winner_count.get(dept, 0)
            winner_share = won / total_winners * 100
            lines.append(
                f"   {dept:<6}{headcount[dept]:<11}{people_share:<13.2f}"
                f"{won:<9}{winner_share:<11.2f}{winner_share - people_share:+.2f}"
            )

        lines.append("")
        lines.append("3. Chi-squared goodness-of-fit test (department winners)")
        chi = self._chi_squared_test(employees, winners)
        if chi is None:
            lines.append("   Not applicable (fewer than 2 departments).")
        else:
            lines.append(f"   Chi-squared statistic: {chi['chi2']:.4f}")
            lines.append(f"   Degrees of freedom   : {chi['df']}")
            lines.append(f"   p-value              : {chi['p']:.4f}")
            lines.append(f"   Conclusion           : {self._conclusion(chi['p'])}")

        lines.append("")
        verdict = self.mark_randomness(employees)
        lines.append("4. Randomness automatic marking")
        lines.append(f"   Verdict: {verdict}")
        lines.append(
            "   (PASS: Z-test p-value and chi-squared p-value both >= "
            f"{self.SIGNIFICANCE_LEVEL}; FAIL: either p-value below {self.SIGNIFICANCE_LEVEL})"
        )
        return lines

    @classmethod
    def _conclusion(cls, p_value):
        if p_value < cls.SIGNIFICANCE_LEVEL:
            return f"Significant difference detected (p < {cls.SIGNIFICANCE_LEVEL})."
        return f"No significant difference detected (p >= {cls.SIGNIFICANCE_LEVEL})."

    def _unique_winners(self):
        if not self._results:
            return []
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    @staticmethod
    def _z_test(employees, winners):
        scores = [e["score"] for e in employees]
        n_all = len(scores)
        if n_all < 2 or not winners:
            return None
        mean_all = sum(scores) / n_all
        # Population standard deviation (sigma of the full employee population)
        sigma = math.sqrt(sum((s - mean_all) ** 2 for s in scores) / n_all)

        n = len(winners)
        winner_mean = sum(e["score"] for e in winners) / n
        result = {
            "overall_mean": mean_all,
            "winner_mean": winner_mean,
            "n": n,
            "z": None,
            "p": None,
        }
        if sigma == 0:
            return result
        z = (winner_mean - mean_all) / (sigma / math.sqrt(n))
        # Two-sided p-value: P(|Z| > |z|) = erfc(|z| / sqrt(2))
        p = math.erfc(abs(z) / math.sqrt(2))
        result["z"] = z
        result["p"] = p
        return result

    @classmethod
    def _chi_squared_test(cls, employees, winners):
        if not employees or not winners:
            return None
        headcount = {}
        for emp in employees:
            dept = cls._department(emp["employee_id"])
            headcount[dept] = headcount.get(dept, 0) + 1
        if len(headcount) < 2:
            return None

        total_people = len(employees)
        total_winners = len(winners)
        winner_count = {dept: 0 for dept in headcount}
        for emp in winners:
            winner_count[cls._department(emp["employee_id"])] += 1

        chi2 = 0.0
        for dept, people in headcount.items():
            expected = total_winners * people / total_people
            if expected <= 0:
                continue
            chi2 += (winner_count[dept] - expected) ** 2 / expected
        df = len(headcount) - 1
        p = cls._chi_squared_sf(chi2, df)
        return {"chi2": chi2, "df": df, "p": p}

    @classmethod
    def _chi_squared_sf(cls, x, df):
        """Survival function of the chi-squared distribution: P(X > x)."""
        if x <= 0:
            return 1.0
        return cls._gamma_upper_regularized(df / 2.0, x / 2.0)

    @staticmethod
    def _gamma_upper_regularized(a, x):
        """Regularized upper incomplete gamma function Q(a, x)."""
        if x <= 0:
            return 1.0
        log_prefix = -x + a * math.log(x) - math.lgamma(a)
        if x < a + 1.0:
            # Series for the lower regularized gamma P(a, x)
            term = 1.0 / a
            total = term
            ap = a
            for _ in range(1000):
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
        return max(0.0, min(1.0, math.exp(log_prefix) * h))

    @staticmethod
    def _department(employee_id):
        return str(employee_id)[:2]
