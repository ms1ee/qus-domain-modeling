"""Result presentation, fairness verification and report generation."""

import math
from collections import OrderedDict
from datetime import datetime

from utils.file_utils import FileUtils


ANSI_RESET = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05  # family-wise significance level, Bonferroni-corrected across tests
RESULT_FILE_PREFIX = "lottery_result"

_FPMIN = 1e-300
_EPS = 3e-14


# ----------------------------------------------------------------------
# Special functions for p-values (standard library only)
# ----------------------------------------------------------------------
def _regularized_gamma_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x), used for chi-squared p-values."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        lower = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, 1.0 - lower)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _two_sided_normal_p(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


class ResultDisplay:
    """Displays draw results, computes the fairness report and saves TXT output."""

    def __init__(self):
        self._results = OrderedDict()
        self._file_utils = FileUtils()

    # ------------------------------------------------------------ results
    def set_results(self, results):
        """Store results: dict of prize name -> list of winning employee dicts."""
        self._results = OrderedDict(
            (name, list(winners)) for name, winners in (results or {}).items()
        )

    def display_results(self):
        """Print winners grouped by prize with colors for the top three prizes."""
        if not self._results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            heading = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            print(self._colorize(heading, color))
            if not winners:
                print("  No winners (draw terminated or no candidates).")
                continue
            for index, employee in enumerate(winners, start=1):
                line = (
                    f"  {index}. Name: {employee['name']} | ID: {employee['employee_id']} | "
                    f"Department: {self._department(employee)} | Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months"
                )
                print(self._colorize(line, color))
            print()

    @staticmethod
    def _colorize(text, color):
        if not color:
            return text
        return f"{color}{text}{ANSI_RESET}"

    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def _all_winners(self):
        winners = []
        for prize_winners in self._results.values():
            winners.extend(prize_winners)
        return winners

    # ---------------------------------------------------------- fairness
    @staticmethod
    def _mean(values):
        return sum(values) / len(values)

    @staticmethod
    def _z_test_mean(sample, mu, sigma):
        """Two-sided one-sample z-test of the sample mean against mu with known sigma.

        sigma is the population standard deviation of participation points.
        Returns (z statistic, p-value).
        """
        n = len(sample)
        sample_mean = sum(sample) / n
        if sigma == 0.0:
            if sample_mean == mu:
                return 0.0, 1.0
            return math.copysign(math.inf, sample_mean - mu), 0.0
        z_stat = (sample_mean - mu) / (sigma / math.sqrt(n))
        return z_stat, _two_sided_normal_p(z_stat)

    def _chi_squared_department_test(self, employees, winners):
        """Chi-squared goodness-of-fit: winner department counts vs headcount proportions.

        Returns (chi2, p_value, min_expected, department table).
        """
        total_people = len(employees)
        total_draws = len(winners)
        population = OrderedDict()
        for employee in employees:
            code = self._department(employee)
            population[code] = population.get(code, 0) + 1
        observed = {code: 0 for code in population}
        for winner in winners:
            code = self._department(winner)
            observed[code] = observed.get(code, 0) + 1

        chi2 = 0.0
        min_expected = math.inf
        table = []
        for code in sorted(population):
            ratio = population[code] / total_people
            expected = total_draws * ratio
            obs = observed.get(code, 0)
            if expected > 0:
                chi2 += (obs - expected) ** 2 / expected
                min_expected = min(min_expected, expected)
            table.append(
                {
                    "code": code,
                    "headcount": population[code],
                    "ratio": ratio,
                    "winners": obs,
                    "winner_ratio": (obs / total_draws) if total_draws else 0.0,
                }
            )
        df = len(population) - 1
        p_value = _regularized_gamma_upper(df / 2.0, chi2 / 2.0)
        return chi2, p_value, min_expected, table

    def _compute_fairness(self, employees):
        if not employees:
            raise ValueError("No employee data available for the fairness report.")
        winners = self._all_winners()
        overall_mean = self._mean([e["score"] for e in employees])
        population_sigma = math.sqrt(
            sum((e["score"] - overall_mean) ** 2 for e in employees) / len(employees)
        )
        winner_scores = [w["score"] for w in winners]

        report = {
            "generated_at": datetime.now(),
            "winner_count": len(winners),
            "winner_mean": self._mean(winner_scores) if winner_scores else None,
            "overall_mean": overall_mean,
            "tests": [],
            "notes": [],
            "department_table": [],
            "is_reasonable": False,
            "conclusion": "",
        }

        if winner_scores:
            z_stat, p_value = self._z_test_mean(winner_scores, overall_mean, population_sigma)
            report["tests"].append(
                {
                    "name": "Z-test",
                    "subject": "Mean participation points of winners vs overall mean",
                    "statistic": z_stat,
                    "p_value": p_value,
                }
            )
        else:
            report["notes"].append("No winners: Z-test skipped.")

        if winners and len({self._department(e) for e in employees}) >= 2:
            chi2, p_value, min_expected, table = self._chi_squared_department_test(employees, winners)
            report["department_table"] = table
            report["tests"].append(
                {
                    "name": "Chi-squared test",
                    "subject": "Department winner ratios vs department headcount ratios",
                    "statistic": chi2,
                    "p_value": p_value,
                }
            )
            if min_expected < 5:
                report["notes"].append(
                    "Some expected department counts are below 5; chi-squared approximation may be rough."
                )
        else:
            report["notes"].append("No winners or only one department: Chi-squared test skipped.")

        # Bonferroni correction: each test is compared against alpha / (number of tests),
        # so a fair lottery is flagged as unreasonable with probability about alpha overall.
        if not report["tests"]:
            report["is_reasonable"] = False
            report["conclusion"] = (
                "No statistical test could be performed, so the lottery cannot be verified as reasonable."
            )
            return report

        adjusted_alpha = SIGNIFICANCE_LEVEL / len(report["tests"])
        all_pass = all(test["p_value"] >= adjusted_alpha for test in report["tests"])
        report["is_reasonable"] = all_pass
        if all_pass:
            report["conclusion"] = (
                "The results look reasonable: no statistically significant deviation was detected "
                f"(all p-values >= Bonferroni-adjusted alpha {adjusted_alpha:.4f})."
            )
        else:
            report["conclusion"] = (
                "The results do not look reasonable: at least one test shows a statistically significant "
                f"deviation (p-value < Bonferroni-adjusted alpha {adjusted_alpha:.4f}). "
                "Manual review is recommended."
            )
        return report

    # ------------------------------------------------------------- text
    def _results_section(self):
        lines = ["[Draw Results]"]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"Prize {position}: {prize_name} (winners: {len(winners)})")
            if not winners:
                lines.append("  No winners (draw terminated or no candidates).")
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"  {index}. Name: {employee['name']} | ID: {employee['employee_id']} | "
                    f"Department: {self._department(employee)} | Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months"
                )
        return lines

    def _fairness_section(self, employees, report):
        lines = ["[Fairness Report]"]
        lines.append(f"Generated at: {report['generated_at']:%Y-%m-%d %H:%M:%S}")
        lines.append(f"Total winner entries: {report['winner_count']}")
        if report["winner_mean"] is not None:
            lines.append(f"Mean participation points of winners: {report['winner_mean']:.4f}")
        else:
            lines.append("Mean participation points of winners: N/A")
        lines.append(f"Overall mean participation points: {report['overall_mean']:.4f}")
        lines.append("")
        lines.append("[Statistical Tests]")
        if not report["tests"]:
            lines.append("No tests performed.")
        adjusted_alpha = SIGNIFICANCE_LEVEL / len(report["tests"]) if report["tests"] else SIGNIFICANCE_LEVEL
        for test in report["tests"]:
            verdict = "significant" if test["p_value"] < adjusted_alpha else "not significant"
            lines.append(f"- {test['name']} ({test['subject']})")
            lines.append(
                f"    statistic = {test['statistic']:.4f}, p-value = {test['p_value']:.4f} -> {verdict}"
            )
        for note in report["notes"]:
            lines.append(f"  Note: {note}")
        lines.append("")
        if report["department_table"]:
            lines.append("[Department Comparison]")
            lines.append(
                f"{'Dept':<8}{'Headcount':<12}{'Headcount %':<14}{'Winners':<10}{'Winner %':<10}"
            )
            for row in report["department_table"]:
                lines.append(
                    f"{row['code']:<8}{row['headcount']:<12}{row['ratio'] * 100:<14.2f}"
                    f"{row['winners']:<10}{row['winner_ratio'] * 100:<10.2f}"
                )
            lines.append("")
        lines.append("[Randomness Automatic Marking]")
        if report["is_reasonable"]:
            lines.append("Randomness check: Reasonable")
            lines.append("Result marked as: REASONABLE")
        else:
            lines.append("Randomness check: Unreasonable")
            lines.append("Result marked as: UNREASONABLE")
        lines.append(f"Conclusion: {report['conclusion']}")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        report = self._compute_fairness(employees)
        print("\n".join(self._fairness_section(employees, report)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT file (results + fairness)."""
        report = self._compute_fairness(employees)
        header = [
            "=" * 60,
            "Cheng Qingdao District 1 Lottery Result",
            f"Generated at: {report['generated_at']:%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            "",
        ]
        body = self._results_section() + [""] + self._fairness_section(employees, report)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the draw results and fairness report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(RESULT_FILE_PREFIX, "txt")
        self._file_utils.write_text(path, content)
        return path
