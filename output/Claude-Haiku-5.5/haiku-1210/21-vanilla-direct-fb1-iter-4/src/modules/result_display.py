"""Display of draw results, fairness report and TXT export."""

from collections import Counter
import datetime
import math

from utils.console import Color, colorize
from utils.file_utils import FileUtils
from utils.stats_utils import two_sided_p_from_z, chi_square_p_value


class ResultDisplay:
    """Presents lottery results and fairness analysis."""

    PRIZE_COLORS = [Color.RED, Color.BLUE, Color.GREEN]
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _department_of(employee_id):
        return str(employee_id)[:2]

    def _winner_line(self, index, winner):
        dept = self._department_of(winner["employee_id"])
        return (f"{index:>3}. {winner['name']:<14} ID: {winner['employee_id']:<12} "
                f"Dept: {dept:<4} Points: {winner['score']:<6} "
                f"Tenure: {winner['tenure']} month(s)")

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def display_results(self):
        if not self.has_results():
            print("No draw results available.")
            return
        print("\n===== Draw Results =====")
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else None
            print(colorize(f"--- {prize_name} ({len(winners)} winner(s)) ---", color))
            if not winners:
                print(colorize("  (No winners: the draw for this prize was terminated)", color))
            for position, winner in enumerate(winners, start=1):
                print(colorize(self._winner_line(position, winner), color))
            print()

    def _results_lines(self):
        lines = ["===== Draw Results ====="]
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  (No winners: the draw for this prize was terminated)")
            for position, winner in enumerate(winners, start=1):
                lines.append(self._winner_line(position, winner))
            lines.append("")
        return lines

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _winner_entries(self):
        entries = []
        for winners in self._results.values():
            entries.extend(winners)
        return entries

    def _compute_fairness(self, employees):
        winners = self._winner_entries()
        total = len(employees)
        if total == 0 or not winners:
            return None

        # Z-test: mean participation points of winners vs overall mean.
        population_scores = [e["score"] for e in employees]
        mu = sum(population_scores) / total
        sigma = math.sqrt(sum((x - mu) ** 2 for x in population_scores) / total)

        winner_scores = [w["score"] for w in winners]
        n = len(winner_scores)
        winner_mean = sum(winner_scores) / n
        if sigma == 0:
            z_value = 0.0
            p_z = 1.0
        else:
            z_value = (winner_mean - mu) / (sigma / math.sqrt(n))
            p_z = two_sided_p_from_z(z_value)

        # Chi-square test: department share of winners vs department proportions.
        dept_totals = Counter(self._department_of(e["employee_id"]) for e in employees)
        dept_observed = Counter(self._department_of(w["employee_id"]) for w in winners)
        chi2 = 0.0
        for dept, dept_count in dept_totals.items():
            expected = n * dept_count / total
            observed = dept_observed.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
        df = len(dept_totals) - 1
        p_chi = chi_square_p_value(chi2, df) if df > 0 else 1.0

        return {
            "winner_count": n,
            "winner_mean": winner_mean,
            "population_mean": mu,
            "z": z_value,
            "p_z": p_z,
            "chi2": chi2,
            "df": df,
            "p_chi": p_chi,
        }

    def _fairness_lines(self, employees):
        lines = ["===== Fairness Report ====="]
        data = self._compute_fairness(employees)
        if data is None:
            lines.append("No winners or employee data available for fairness analysis.")
            return lines

        alpha = self.SIGNIFICANCE_LEVEL
        z_ok = data["p_z"] > alpha
        chi_ok = data["p_chi"] > alpha

        lines.append("1) Z-test on participation points (winners vs overall):")
        lines.append(f"   Winner count: {data['winner_count']}")
        lines.append(f"   Winners' mean points: {data['winner_mean']:.4f}")
        lines.append(f"   Overall mean points: {data['population_mean']:.4f}")
        lines.append(f"   z = {data['z']:.4f}, p-value = {data['p_z']:.4f}")
        lines.append(f"   Result: {'Consistent (p > 0.05)' if z_ok else 'Inconsistent (p <= 0.05)'}")
        lines.append("")
        lines.append("2) Chi-square test on department ratios (winners vs department proportions):")
        lines.append(f"   chi2 = {data['chi2']:.4f}, df = {data['df']}, p-value = {data['p_chi']:.4f}")
        lines.append(f"   Result: {'Consistent (p > 0.05)' if chi_ok else 'Inconsistent (p <= 0.05)'}")
        lines.append("")
        if z_ok and chi_ok:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness; review recommended")
        return lines

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        if not self.has_results():
            print("No draw results available.")
            return
        print()
        for line in self._fairness_lines(employees):
            print(line)
        print()

    def generate_report_content(self, employees):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = ["Cheng Qingdao District 1 Lottery Results", f"Generated at: {now}", ""]
        if self.has_results():
            lines.extend(self._results_lines())
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        lines.append("")
        return "\n".join(lines)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self._file_utils.make_result_filename()
        path = self._file_utils.get_output_path(filename)
        self._file_utils.write_text(path, content)
        return path
