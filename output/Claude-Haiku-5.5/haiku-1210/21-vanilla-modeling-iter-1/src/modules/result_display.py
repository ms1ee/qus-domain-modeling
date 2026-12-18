"""Result presentation, fairness analysis and TXT report generation."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05


def _department(employee_id):
    return str(employee_id)[:2]


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _chi2_survival(x, df):
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if x <= 0:
        return 1.0
    a = df / 2.0
    half_x = x / 2.0
    if half_x < a + 1.0:
        return 1.0 - _gamma_series(a, half_x)
    return _gamma_continued_fraction(a, half_x)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves TXT reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of employee dicts."""
        self._results = {name: list(group) for name, group in (results or {}).items()}

    # ----------------------------------------------------------- result view
    def _result_lines(self, colored):
        lines = []
        if not self._results:
            return ["No draw results available."]

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if colored and position < len(PRIZE_COLORS) else ""
            reset = RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. Name: {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {_department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Length of employment: {winner['tenure']} month(s){reset}"
                )
            lines.append("")
        return lines

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        for line in self._result_lines(colored=True):
            print(line)

    # ------------------------------------------------------------- fairness
    def _compute_fairness(self, employees):
        winners = [w for group in self._results.values() for w in group]
        total = len(employees)

        metrics = {
            "winner_count": len(winners),
            "overall_mean": None,
            "winner_mean": None,
            "z": None,
            "z_p": 1.0,
            "rows": [],
            "chi2": 0.0,
            "df": 0,
            "chi2_p": 1.0,
            "consistent": False,
        }
        if total == 0:
            return metrics

        scores = [float(e["score"]) for e in employees]
        mean = sum(scores) / total
        sigma = math.sqrt(sum((s - mean) ** 2 for s in scores) / total)
        metrics["overall_mean"] = mean

        if winners:
            winner_scores = [float(w["score"]) for w in winners]
            winner_mean = sum(winner_scores) / len(winner_scores)
            metrics["winner_mean"] = winner_mean
            if sigma > 0:
                z = (winner_mean - mean) / (sigma / math.sqrt(len(winners)))
                metrics["z"] = z
                metrics["z_p"] = math.erfc(abs(z) / math.sqrt(2.0))
            else:
                metrics["z"] = 0.0
                metrics["z_p"] = 1.0

        headcount = Counter(_department(e["employee_id"]) for e in employees)
        won = Counter(_department(w["employee_id"]) for w in winners)
        chi2 = 0.0
        rows = []
        for code in sorted(headcount):
            proportion = headcount[code] / total
            expected = len(winners) * proportion
            observed = won.get(code, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            rows.append({
                "code": code,
                "headcount": headcount[code],
                "proportion": proportion,
                "expected": expected,
                "observed": observed,
            })

        df = len(headcount) - 1
        metrics["rows"] = rows
        metrics["chi2"] = chi2
        metrics["df"] = df
        if winners and df > 0:
            metrics["chi2_p"] = _chi2_survival(chi2, df)
        else:
            metrics["chi2_p"] = 1.0

        metrics["consistent"] = bool(
            winners
            and metrics["z_p"] > SIGNIFICANCE_LEVEL
            and metrics["chi2_p"] > SIGNIFICANCE_LEVEL
        )
        return metrics

    def _fairness_lines(self, employees):
        metrics = self._compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "[Z-test: mean participation points of winners vs overall mean]",
        ]
        if metrics["winner_count"] == 0:
            lines.append("  No winners to analyze.")
            lines.append("")
            lines.append("Conclusion: No winners to analyze.")
            return lines

        lines.append(f"  Overall mean points: {metrics['overall_mean']:.4f}")
        lines.append(
            f"  Winners' mean points: {metrics['winner_mean']:.4f} "
            f"(n = {metrics['winner_count']})"
        )
        lines.append(f"  Z = {metrics['z']:.4f}, p-value = {metrics['z_p']:.4f}")
        lines.append("")
        lines.append("[Chi-square test: department winner ratio vs department proportion]")
        lines.append("  Dept | Headcount | Proportion | Expected | Observed")
        for row in metrics["rows"]:
            lines.append(
                f"  {row['code']:>4} | {row['headcount']:>9} | {row['proportion']:>10.4f} | "
                f"{row['expected']:>8.4f} | {row['observed']:>8}"
            )
        lines.append(
            f"  chi2 = {metrics['chi2']:.4f}, df = {metrics['df']}, "
            f"p-value = {metrics['chi2_p']:.4f}"
        )
        lines.append("")
        if metrics["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05)")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ----------------------------------------------------------- TXT report
    def generate_report_content(self, employees):
        """Return the full TXT report content (results and fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report to the current directory and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path()
        self._file_utils.write_text_file(path, content)
        return path
