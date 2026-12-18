"""Result presentation and fairness verification."""

import math
from collections import Counter
from datetime import datetime

from utils.console import colorize
from utils.file_utils import FileUtils
from utils.stats_utils import (
    chi_square_p_value,
    department_of,
    mean,
    population_std,
    two_sided_p_value,
)


class ResultDisplay:
    PRIZE_COLORS = ("red", "blue", "green")
    P_THRESHOLD = 0.05

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        lines = self._result_lines()
        if not lines:
            print("No draw results available. Please run a lottery first.")
            return
        for text, color in lines:
            print(colorize(text, color))

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {generated}",
            "",
        ]
        if self._results:
            lines += [text for text, _ in self._result_lines()]
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        path = self._file_utils.generate_result_filename()
        self._file_utils.write_text(path, self.generate_report_content(employees))
        return path

    # ----- internal helpers -----

    def _result_lines(self):
        """Return list of (text, color) tuples describing the grouped winners."""
        lines = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else None
            lines.append((f"=== {prize_name} ({len(winners)} winner(s)) ===", color))
            if not winners:
                lines.append(("  No winners drawn for this prize.", color))
                lines.append(("", None))
                continue
            lines.append((
                "  {:<5} {:<20} {:<12} {:<6} {:<8} {}".format(
                    "No.", "Name", "Employee ID", "Dept", "Points", "Tenure (months)"),
                color,
            ))
            for i, e in enumerate(winners, 1):
                lines.append((
                    "  {:<5} {:<20} {:<12} {:<6} {:<8} {}".format(
                        i, e["name"], e["employee_id"], department_of(e["employee_id"]),
                        e["score"], e["tenure"]),
                    color,
                ))
            lines.append(("", None))
        return lines

    def _verdict(self, p_value):
        if p_value > self.P_THRESHOLD:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def _unique_winners(self):
        """Each employee is counted once, even if they won several prizes."""
        seen = set()
        unique = []
        for group in self._results.values():
            for winner in group:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        result = {
            "population": len(employees),
            "winner_count": len(winners),
            "population_mean": None,
            "winner_mean": None,
            "z": None,
            "z_p": None,
            "chi2": None,
            "chi2_p": None,
            "df": None,
            "departments": [],
        }
        if not employees or not winners:
            return result

        scores = [e["score"] for e in employees]
        pop_mean = mean(scores)
        pop_std = population_std(scores, pop_mean)
        win_mean = mean([w["score"] for w in winners])
        n_w = len(winners)
        if pop_std > 0:
            z = (win_mean - pop_mean) / (pop_std / math.sqrt(n_w))
        else:
            z = 0.0
        z_p = two_sided_p_value(z)

        total = len(employees)
        pop_counts = Counter(department_of(e["employee_id"]) for e in employees)
        win_counts = Counter(department_of(w["employee_id"]) for w in winners)
        chi2 = 0.0
        rows = []
        for dept in sorted(pop_counts):
            pop_count = pop_counts[dept]
            expected = n_w * pop_count / total
            observed = win_counts.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            rows.append({
                "dept": dept,
                "population_ratio": pop_count / total,
                "winner_ratio": observed / n_w,
                "observed": observed,
                "expected": expected,
            })
        df = len(rows) - 1
        chi2_p = chi_square_p_value(chi2, df)

        result.update({
            "population_mean": pop_mean,
            "winner_mean": win_mean,
            "z": z,
            "z_p": z_p,
            "chi2": chi2,
            "chi2_p": chi2_p,
            "df": df,
            "departments": rows,
        })
        return result

    def _fairness_lines(self, employees):
        fair = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        if fair["winner_count"] == 0 or fair["population"] == 0:
            lines.append("Insufficient data to compute the fairness report (no winners).")
            return lines

        lines.append(f"Total employees: {fair['population']}")
        lines.append(f"Total unique winners: {fair['winner_count']}")
        lines.append("")
        lines.append("1. Participation points: Z-test (winners' mean vs. overall mean)")
        lines.append(f"   Overall mean points: {fair['population_mean']:.2f}")
        lines.append(f"   Winners' mean points: {fair['winner_mean']:.2f}")
        lines.append(f"   Z = {fair['z']:.4f}, p-value = {fair['z_p']:.4f}")
        lines.append(f"   Result: {self._verdict(fair['z_p'])}")
        lines.append("")
        lines.append("2. Department winner ratios: Chi-square test")
        lines.append("   {:<6} {:>14} {:>12} {:>10} {:>10}".format(
            "Dept", "Population %", "Winner %", "Observed", "Expected"))
        for row in fair["departments"]:
            lines.append("   {:<6} {:>13.2f}% {:>11.2f}% {:>10d} {:>10.2f}".format(
                row["dept"],
                row["population_ratio"] * 100,
                row["winner_ratio"] * 100,
                row["observed"],
                row["expected"],
            ))
        lines.append(
            f"   Chi-square (chi2) = {fair['chi2']:.4f}, df = {fair['df']}, "
            f"p-value = {fair['chi2_p']:.4f}"
        )
        lines.append(f"   Result: {self._verdict(fair['chi2_p'])}")
        lines.append("")
        return lines
