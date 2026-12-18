"""Result presentation, fairness report generation and TXT export."""

import math
from collections import Counter
from datetime import datetime

from modules.employee_manager import department_code
from utils.file_utils import FileUtils
from utils.stats import chi_square_sf, mean, normal_two_sided_p, sample_stdev

RESET = "\033[0m"
COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------- results view
    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        for line in self._result_lines(use_color=True):
            print(line)

    @staticmethod
    def _color_for(prize_name):
        lowered = prize_name.lower()
        if "first" in lowered or "一等" in prize_name:
            return "red"
        if "second" in lowered or "二等" in prize_name:
            return "blue"
        if "third" in lowered or "三等" in prize_name:
            return "green"
        return "default"

    @staticmethod
    def _colorize(text, color, use_color):
        if not use_color:
            return text
        return f"{COLOR_CODES.get(color, '')}{text}{RESET}" if COLOR_CODES.get(color) else text

    def _result_lines(self, use_color):
        if not self.results:
            return ["No draw results available."]
        lines = ["=== Draw Results ==="]
        for prize_name, winners in self.results.items():
            color = self._color_for(prize_name)
            header = f"--- {prize_name} ({len(winners)} winner(s)) ---"
            lines.append(self._colorize(header, color, use_color))
            if not winners:
                lines.append("  No winners.")
            for index, emp in enumerate(winners, start=1):
                row = (
                    f"{index:>3}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {department_code(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
                lines.append(self._colorize(row, color, use_color))
            lines.append("")
        return lines

    # ---------------------------------------------------------------- fairness
    def compute_fairness(self, employees):
        """Compute Z-test and chi-square statistics for the draw results."""
        winners = [emp for group in self.results.values() for emp in group]
        n_winners = len(winners)
        total = len(employees)

        all_scores = [e["score"] for e in employees]
        overall_mean = mean(all_scores)
        overall_sd = sample_stdev(all_scores)
        winner_mean = mean([w["score"] for w in winners]) if winners else None

        if n_winners == 0:
            z_stat, z_p = 0.0, 1.0
        elif total < 2 or overall_sd == 0:
            z_stat, z_p = 0.0, 1.0
        else:
            z_stat = (winner_mean - overall_mean) / (overall_sd / math.sqrt(n_winners))
            z_p = normal_two_sided_p(z_stat)

        headcount = Counter(department_code(e) for e in employees)
        observed = Counter(department_code(w) for w in winners)
        chi_stat = 0.0
        dept_rows = []
        for code in sorted(headcount):
            proportion = headcount[code] / total if total else 0.0
            expected = n_winners * proportion
            obs = observed.get(code, 0)
            if expected > 0:
                chi_stat += (obs - expected) ** 2 / expected
            ratio = obs / n_winners if n_winners else 0.0
            dept_rows.append((code, headcount[code], proportion, obs, ratio))
        degrees = max(len(headcount) - 1, 0)
        if n_winners == 0:
            chi_p = 1.0
        else:
            chi_p = chi_square_sf(chi_stat, degrees)

        consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
        return {
            "n_winners": n_winners,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "z": z_stat,
            "z_p": z_p,
            "chi": chi_stat,
            "chi_p": chi_p,
            "df": degrees,
            "dept_rows": dept_rows,
            "consistent": consistent,
        }

    def _fairness_lines(self, employees):
        f = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total winners drawn: {f['n_winners']}",
        ]
        if f["n_winners"] == 0:
            lines.append("No winners drawn; fairness tests are not applicable.")
            return lines
        lines.append(
            f"Mean participation points - winners: {f['winner_mean']:.2f}, "
            f"overall: {f['overall_mean']:.2f}"
        )
        lines.append(
            f"Z-test (winners' mean points vs overall mean): z = {f['z']:.4f}, "
            f"p-value = {f['z_p']:.4f}"
        )
        lines.append(
            f"Chi-square test (department winner ratio vs headcount proportion): "
            f"chi2 = {f['chi']:.4f}, df = {f['df']}, p-value = {f['chi_p']:.4f}"
        )
        lines.append("Department breakdown:")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}"
        )
        for code, headcount, proportion, obs, ratio in f["dept_rows"]:
            lines.append(
                f"  {code:<6}{headcount:>10}{proportion * 100:>11.2f}%"
                f"{obs:>9}{ratio * 100:>10.2f}%"
            )
        if f["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05)")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------- file output
    def generate_report_content(self, employees):
        """Return the full text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to a TXT file; return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_result_path()
        return self.file_utils.write_text(path, content)
