"""Result presentation, fairness report and TXT export."""

import datetime
import math
import os
import statistics
from collections import Counter

from utils.file_utils import FileUtils


def _gamma_upper_regularized(a, x):
    """Regularized upper incomplete gamma Q(a, x), standard library only."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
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
        p_value = total * math.exp(log_prefactor)
        return max(0.0, 1.0 - p_value)
    # Continued fraction (Lentz) for Q(a, x)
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
    return min(1.0, math.exp(log_prefactor) * h)


def chi_square_p_value(statistic, degrees_of_freedom):
    """Survival function of the chi-squared distribution (upper-tail p-value)."""
    if degrees_of_freedom <= 0:
        return 1.0
    return _gamma_upper_regularized(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    REPORT_DIRECTORY = "output"
    ALPHA = 0.05
    COLOR_CODES = {
        1: "\033[31m",  # First Prize: red
        2: "\033[34m",  # Second Prize: blue
        3: "\033[32m",  # Third Prize: green
    }
    COLOR_RESET = "\033[0m"

    def __init__(self):
        self._file_utils = FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------
    # Draw results
    # ------------------------------------------------------------------
    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        for line in self._results_lines(colored=True):
            print(line)

    def _results_lines(self, colored=False):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            color = self.COLOR_CODES.get(position) if colored else None
            header = f"[{prize_name}] ({len(winners)} winner(s))"
            lines.append(self._colorize(header, color))
            if not winners:
                lines.append("  (no winners - draw terminated or not enough candidates)")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {self._department_code(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
                )
                lines.append(self._colorize(row, color))
            lines.append("")
        return lines

    def _colorize(self, text, color):
        if color is None:
            return text
        return f"{color}{text}{self.COLOR_RESET}"

    # ------------------------------------------------------------------
    # Fairness report
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Result Report",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path.

        File name format: lottery_result_YYYYMMDD_HHMMSS.txt
        """
        content = self.generate_report_content(employees)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.REPORT_DIRECTORY, f"lottery_result_{timestamp}.txt")
        return self._file_utils.write_text(path, content)

    def _fairness_lines(self, employees):
        data = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        lines.append(f"Unique winners: {data['winner_count']}")
        lines.append(f"Overall mean participation points (all employees): {data['overall_mean']:.4f}")
        if data["winner_count"] == 0:
            lines.append("No winners were drawn; the statistical fairness tests are not applicable.")
            lines.append("Randomness marking: NOT EVALUATED (no winners).")
            lines.append("Randomness verdict: NOT EVALUATED (no winners).")
            return lines

        lines.append("")
        lines.append("--- Z-test: winners' mean participation points vs. overall mean ---")
        lines.append(f"Mean participation points of winners: {data['winner_mean']:.4f}")
        lines.append(
            "Z-test (one-sample, population SD): "
            f"z = {data['z']:.4f}, two-sided p-value = {data['p']:.4f}"
        )
        if data["p"] < self.ALPHA:
            lines.append("Interpretation: winners' mean points differ significantly from the overall mean (p < 0.05).")
        else:
            lines.append("Interpretation: no significant difference between winners and overall mean (p >= 0.05).")

        lines.append("")
        lines.append("--- Chi-squared test: department winner distribution vs. department proportion ---")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>10}{'Win ratio':>12}")
        for dept in data["departments"]:
            lines.append(
                f"  {dept['code']:<6}{dept['headcount']:>10}"
                f"{dept['proportion'] * 100:>11.2f}%"
                f"{dept['winner_count']:>10}"
                f"{dept['winner_ratio'] * 100:>11.2f}%"
            )
        if data["chi2"] is None:
            lines.append("Chi-squared test: not applicable (only one department).")
        else:
            lines.append(
                f"Chi-squared statistic = {data['chi2']:.4f}, "
                f"degrees of freedom = {data['dof']}, p-value = {data['chi2_p']:.4f}"
            )

        lines.append("")
        z_ok = data["p"] >= self.ALPHA
        chi_ok = data["chi2_p"] is None or data["chi2_p"] >= self.ALPHA
        passed = z_ok and chi_ok
        lines.append(f"Randomness marking: {'PASS' if passed else 'FAIL'}")
        verdict = "PASS (consistent with random selection)" if passed else "FAIL (possible bias detected)"
        lines.append(f"Randomness verdict: {verdict}")
        return lines

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        total = len(employees)
        overall_scores = [employee["score"] for employee in employees]
        overall_mean = sum(overall_scores) / total if total else 0.0

        data = {
            "winner_count": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": None,
            "z": None,
            "p": None,
            "chi2": None,
            "dof": None,
            "chi2_p": None,
            "departments": [],
        }
        if not winners or total == 0:
            return data

        n = len(winners)
        winner_mean = sum(winner["score"] for winner in winners) / n
        sigma = statistics.pstdev(overall_scores)
        if sigma > 0:
            z = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
        else:
            z = 0.0
        p_value = math.erfc(abs(z) / math.sqrt(2))

        headcounts = Counter(self._department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(self._department_code(w["employee_id"]) for w in winners)
        departments = []
        chi2 = 0.0
        for code in sorted(headcounts):
            proportion = headcounts[code] / total
            observed = winner_counts.get(code, 0)
            expected = n * proportion
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            departments.append({
                "code": code,
                "headcount": headcounts[code],
                "proportion": proportion,
                "winner_count": observed,
                "winner_ratio": observed / n,
            })

        dof = len(departments) - 1
        if dof >= 1:
            chi2_p = chi_square_p_value(chi2, dof)
            data.update({"chi2": chi2, "dof": dof, "chi2_p": chi2_p})

        data.update({
            "winner_mean": winner_mean,
            "z": z,
            "p": p_value,
            "departments": departments,
        })
        return data

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    @staticmethod
    def _department_code(employee_id):
        return employee_id[:2]
