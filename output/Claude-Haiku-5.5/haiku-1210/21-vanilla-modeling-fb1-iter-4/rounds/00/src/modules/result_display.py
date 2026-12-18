"""Result presentation, fairness analysis (Z-test and chi-square) and TXT report export."""

import math
import os
import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


ANSI_RESET = "\033[0m"
ANSI_RED = "\033[31m"
ANSI_BLUE = "\033[34m"
ANSI_GREEN = "\033[32m"

# Colors are assigned by prize name: First = red, Second = blue, Third = green, others = default.
_PRIZE_COLOR_KEYWORDS = (
    (("first", "一等奖"), ANSI_RED),
    (("second", "二等奖"), ANSI_BLUE),
    (("third", "三等奖"), ANSI_GREEN),
)

SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ----------------------------------------------------------------- results
    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery (order preserved)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        if not self._results:
            print("No draw results available.")
            return
        for name, winners in self._results.items():
            color = self._color_for_prize(name)
            lines = self._format_prize_group(name, winners)
            if color:
                print(color + "\n".join(lines) + ANSI_RESET)
            else:
                print("\n".join(lines))
            print()

    def _format_prize_group(self, name, winners):
        lines = [f"=== {name} ({len(winners)} winner(s)) ==="]
        if not winners:
            lines.append("  No winners (draw terminated or not enough candidates).")
            return lines
        for index, employee in enumerate(winners, 1):
            lines.append(
                f"  {index}. Name: {employee['name']} | ID: {employee['employee_id']} | "
                f"Dept: {self._department(employee)} | Points: {employee['score']} | "
                f"Tenure: {employee['tenure']} months"
            )
        return lines

    @staticmethod
    def _color_for_prize(name):
        lowered = name.casefold()
        for keywords, color in _PRIZE_COLOR_KEYWORDS:
            if any(keyword in lowered or keyword in name for keyword in keywords):
                return color
        return ""

    # --------------------------------------------------------------- fairness
    @staticmethod
    def _department(employee):
        return employee.get("department") or employee["employee_id"][:2]

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def calculate_fairness(self, employees):
        """Compute the fairness statistics for the current results."""
        total_n = len(employees)
        winners = self._all_winners()
        winner_n = len(winners)
        overall_scores = [e["score"] for e in employees]
        mean_overall = sum(overall_scores) / total_n if total_n else 0.0

        stats = {
            "total_employees": total_n,
            "winner_count": winner_n,
            "available": False,
            "mean_overall": mean_overall,
            "mean_winners": 0.0,
            "z_statistic": 0.0,
            "z_p_value": 1.0,
            "chi_square": 0.0,
            "degrees_of_freedom": 0,
            "chi_p_value": 1.0,
            "dept_rows": [],
            "consistent": False,
        }
        if total_n == 0 or winner_n == 0:
            return stats

        # Z-test: mean participation points of winners vs overall mean.
        mean_winners = sum(w["score"] for w in winners) / winner_n
        sd_overall = statistics.stdev(overall_scores) if total_n > 1 else 0.0
        standard_error = sd_overall / math.sqrt(winner_n)
        difference = mean_winners - mean_overall
        if standard_error > 0:
            z = difference / standard_error
        elif difference == 0:
            z = 0.0
        else:
            z = math.copysign(float("inf"), difference)
        z_p = math.erfc(abs(z) / math.sqrt(2))  # two-tailed p-value

        # Chi-square: winner distribution across departments vs headcount proportions.
        headcount = Counter(self._department(e) for e in employees)
        observed = Counter(self._department(w) for w in winners)
        dept_rows = []
        chi_square = 0.0
        for code in sorted(headcount):
            expected = winner_n * headcount[code] / total_n
            obs = observed.get(code, 0)
            chi_square += (obs - expected) ** 2 / expected
            dept_rows.append({
                "code": code,
                "headcount": headcount[code],
                "headcount_ratio": headcount[code] / total_n,
                "winners": obs,
                "winner_ratio": obs / winner_n,
            })
        degrees = len(headcount) - 1
        chi_p = self._chi_square_sf(chi_square, degrees) if degrees >= 1 else 1.0

        stats.update({
            "available": True,
            "mean_winners": mean_winners,
            "z_statistic": z,
            "z_p_value": z_p,
            "chi_square": chi_square,
            "degrees_of_freedom": degrees,
            "chi_p_value": chi_p,
            "dept_rows": dept_rows,
            "consistent": z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL,
        })
        return stats

    @staticmethod
    def _chi_square_sf(x, df):
        """Survival function of the chi-square distribution: P(X > x)."""
        if x <= 0:
            return 1.0
        return ResultDisplay._regularized_gamma_q(df / 2.0, x / 2.0)

    @staticmethod
    def _regularized_gamma_q(a, x):
        """Upper regularized incomplete gamma function Q(a, x)."""
        if x <= 0:
            return 1.0
        if x < a + 1.0:
            return 1.0 - ResultDisplay._gamma_p_series(a, x)
        return ResultDisplay._gamma_q_continued_fraction(a, x)

    @staticmethod
    def _gamma_p_series(a, x):
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        log_prefix = -x + a * math.log(x) - math.lgamma(a)
        return total * math.exp(log_prefix)

    @staticmethod
    def _gamma_q_continued_fraction(a, x):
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
            if abs(delta - 1.0) < 1e-15:
                break
        log_prefix = -x + a * math.log(x) - math.lgamma(a)
        return math.exp(log_prefix) * h

    def _format_fairness(self, employees):
        stats = self.calculate_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {stats['total_employees']}",
            f"Total winner positions: {stats['winner_count']}",
        ]
        if not stats["available"]:
            lines.append("No winners were drawn; the fairness report is unavailable.")
            return lines

        lines.extend([
            "",
            "[Z-test] Participation points: winners vs overall",
            f"  Mean points of winners: {stats['mean_winners']:.4f}",
            f"  Mean points overall:    {stats['mean_overall']:.4f}",
            f"  Z statistic:            {stats['z_statistic']:.4f}",
            f"  p-value (two-tailed):   {stats['z_p_value']:.4f}",
            "",
            "[Chi-square test] Winner ratio vs department headcount ratio",
            f"  {'Dept':<8}{'Headcount':<12}{'Headcount %':<14}{'Winners':<10}{'Winner %':<10}",
        ])
        for row in stats["dept_rows"]:
            lines.append(
                f"  {row['code']:<8}{row['headcount']:<12}{row['headcount_ratio'] * 100:<14.2f}"
                f"{row['winners']:<10}{row['winner_ratio'] * 100:<10.2f}"
            )
        lines.extend([
            f"  Chi-square value (chi2): {stats['chi_square']:.4f}",
            f"  Degrees of freedom:      {stats['degrees_of_freedom']}",
            f"  p-value:                 {stats['chi_p_value']:.4f}",
            "",
        ])
        if stats["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness (p > 0.05).")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05 for at least one test).")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._format_fairness(employees)))

    # ---------------------------------------------------------------- export
    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "",
        ]
        if not self._results:
            lines.append("No draw results available.")
        else:
            for name, winners in self._results.items():
                lines.extend(self._format_prize_group(name, winners))
                lines.append("")
        lines.append("")
        lines.extend(self._format_fairness(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt in the current directory. Returns the path."""
        now = datetime.now()
        path = os.path.join(os.getcwd(), self._file_utils.build_result_filename(now))
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(path, content)
