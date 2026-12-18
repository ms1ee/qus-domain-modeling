"""Result presentation, fairness report generation, and TXT export."""

import os
from collections import Counter
from datetime import datetime

from modules.fairness import SIGNIFICANCE_LEVEL, FairnessAnalyzer
from utils.file_utils import FileUtils

RESET_CODE = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}


class ResultDisplay:
    """Displays draw results, fairness reports, and saves TXT output."""

    def __init__(self):
        self.results = {}
        self.prize_colors = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in results.items()}
        self.prize_colors = {name: self._color_for_prize(name) for name in self.results}

    @staticmethod
    def _color_for_prize(name):
        lowered = name.lower()
        if "first" in lowered or "一等" in name:
            return "red"
        if "second" in lowered or "二等" in name:
            return "blue"
        if "third" in lowered or "三等" in name:
            return "green"
        return "default"

    @staticmethod
    def _department_code(employee):
        return str(employee["employee_id"])[:2]

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    def _group_lines(self, colored):
        if not self.results:
            return ["No draw results available."]
        header = (
            f"{'No.':>4}  {'Name':<12}{'Employee ID':<13}{'Dept':<6}"
            f"{'Points':>8}{'Tenure(m)':>11}"
        )
        lines = []
        for name, winners in self.results.items():
            color = self.prize_colors.get(name, "default")
            prefix = ANSI_COLORS[color] if colored else ""
            suffix = RESET_CODE if colored and prefix else ""
            lines.append(f"{prefix}[{name}] winners: {len(winners)}{suffix}")
            if not winners:
                lines.append(f"{prefix}  (no winners drawn for this prize){suffix}")
                lines.append("")
                continue
            lines.append(f"{prefix}{header}{suffix}")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"{index:>4}  {employee['name']:<12}{employee['employee_id']:<13}"
                    f"{self._department_code(employee):<6}{employee['score']:>8}"
                    f"{employee['tenure']:>11}"
                )
                lines.append(f"{prefix}{row}{suffix}")
            lines.append("")
        return lines

    def display_results(self):
        """Print draw results grouped by prize, with per-prize terminal colors."""
        print("\n".join(self._group_lines(colored=True)))

    def _analyze(self, employees):
        winners = self._unique_winners()
        if not employees or not winners:
            return None

        winner_scores = [float(e["score"]) for e in winners]
        population_scores = [float(e["score"]) for e in employees]
        z_stat, z_p = self._analyzer.z_test(winner_scores, population_scores)

        winner_groups = [self._department_code(e) for e in winners]
        population_groups = [self._department_code(e) for e in employees]
        chi2, chi_p, df = self._analyzer.chi_square_test(winner_groups, population_groups)

        pop_counts = Counter(population_groups)
        win_counts = Counter(winner_groups)
        total_pop = len(employees)
        total_win = len(winners)
        dept_rows = []
        for code in sorted(pop_counts):
            pop_count = pop_counts[code]
            win_count = win_counts.get(code, 0)
            dept_rows.append(
                {
                    "code": code,
                    "headcount": pop_count,
                    "ratio": pop_count / total_pop,
                    "winners": win_count,
                    "winner_ratio": win_count / total_win,
                    "expected": total_win * pop_count / total_pop,
                }
            )

        consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
        return {
            "population_size": total_pop,
            "winner_count": total_win,
            "population_mean": sum(population_scores) / total_pop,
            "winner_mean": sum(winner_scores) / total_win,
            "z_statistic": z_stat,
            "z_p_value": z_p,
            "chi2": chi2,
            "chi2_p_value": chi_p,
            "df": df,
            "min_expected": min(row["expected"] for row in dept_rows),
            "dept_rows": dept_rows,
            "consistent": consistent,
        }

    def _fairness_lines(self, employees):
        analysis = self._analyze(employees)
        lines = [
            "FAIRNESS REPORT",
            "=" * 60,
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Population size: {len(employees)}",
        ]
        if analysis is None:
            lines.append("Unique winners: 0")
            lines.append("No winners available for fairness evaluation.")
            return lines

        lines.append(f"Unique winners: {analysis['winner_count']}")
        lines.append("")
        lines.append("1) Z-test: participation points of winners vs. overall")
        lines.append(f"   Overall mean points : {analysis['population_mean']:.4f}")
        lines.append(f"   Winners mean points : {analysis['winner_mean']:.4f}")
        lines.append(f"   Z statistic         : {analysis['z_statistic']:.4f}")
        lines.append(f"   p-value             : {analysis['z_p_value']:.4f}")
        lines.append("")
        lines.append("2) Chi-square test: department winner ratios vs. department proportions")
        lines.append(f"   Chi-square value    : {analysis['chi2']:.4f}")
        lines.append(f"   Degrees of freedom  : {analysis['df']}")
        lines.append(f"   p-value             : {analysis['chi2_p_value']:.4f}")
        if analysis["min_expected"] < 5:
            lines.append("   Note: some expected counts are below 5; chi-square results are approximate.")
        lines.append("")
        lines.append("Department breakdown:")
        lines.append(
            f"   {'Dept':<6}{'Headcount':>10}{'Ratio':>10}{'Winners':>10}{'WinnerRatio':>14}"
        )
        for row in analysis["dept_rows"]:
            lines.append(
                f"   {row['code']:<6}{row['headcount']:>10}{row['ratio']:>10.2%}"
                f"{row['winners']:>10}{row['winner_ratio']:>14.2%}"
            )
        lines.append("")
        if analysis["consistent"]:
            lines.append(
                f"Result: Statistically consistent with randomness (both p-values > {SIGNIFICANCE_LEVEL})"
            )
        else:
            lines.append(
                f"Result: Not statistically consistent with randomness (a p-value <= {SIGNIFICANCE_LEVEL})"
            )
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English. employees: the full employee list."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Text content of the TXT result file."""
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
            "DRAW RESULTS",
            "-" * 60,
        ]
        lines.extend(self._group_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report to a TXT file; returns its path."""
        content = self.generate_report_content(employees)
        file_name = self._file_utils.generate_result_filename(datetime.now())
        path = os.path.join(os.getcwd(), file_name)
        self._file_utils.write_text_file(path, content)
        return path
