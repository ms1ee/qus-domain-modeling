"""Result presentation, fairness report and TXT export."""
from collections import Counter
from datetime import datetime

from modules.employee_list import EMPLOYEE_TABLE_HEADER, department_code, format_employee_row
from utils.file_utils import FileUtils
from utils.stat_tests import chi_square_test, mean, z_test

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # first red, second blue, third green
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness report, and saves them to TXT files."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize."""
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Plain text content for the TXT result file."""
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
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt."""
        path = self._file_utils.build_result_path()
        self._file_utils.write_text(path, self.generate_report_content(employees))
        return path

    def _result_lines(self, use_color):
        if not self._results:
            return ["No draw results available."]
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners: draw terminated or no candidates){reset}")
                continue
            lines.append(f"{color}{EMPLOYEE_TABLE_HEADER}{reset}")
            for index, employee in enumerate(winners, start=1):
                lines.append(f"{color}{format_employee_row(index, employee)}{reset}")
        return lines

    def _flatten_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def _compute_fairness(self, employees):
        population = list(employees or [])
        winners = self._flatten_winners()
        data = {
            "winner_count": len(winners),
            "mean_winners": None,
            "mean_overall": mean(e["score"] for e in population) if population else None,
            "z": None,
            "z_p": None,
            "chi2": None,
            "chi2_df": None,
            "chi2_p": None,
            "departments": [],
            "consistent": None,
        }
        if not population or not winners:
            return data

        winner_scores = [w["score"] for w in winners]
        data["mean_winners"] = mean(winner_scores)
        z_result = z_test(winner_scores, [e["score"] for e in population])
        if z_result is not None:
            data["z"], data["z_p"] = z_result

        headcount = Counter(department_code(e["employee_id"]) for e in population)
        win_counts = Counter(department_code(w["employee_id"]) for w in winners)
        total_population = len(population)
        total_winners = len(winners)
        departments = sorted(headcount)
        observed = [win_counts.get(code, 0) for code in departments]
        expected = [total_winners * headcount[code] / total_population for code in departments]
        chi_result = chi_square_test(observed, expected)
        if chi_result is not None:
            data["chi2"], data["chi2_df"], data["chi2_p"] = chi_result

        data["departments"] = [
            (
                code,
                headcount[code],
                headcount[code] / total_population,
                win_counts.get(code, 0),
                win_counts.get(code, 0) / total_winners,
            )
            for code in departments
        ]

        p_values = [p for p in (data["z_p"], data["chi2_p"]) if p is not None]
        if p_values:
            data["consistent"] = all(p > SIGNIFICANCE_LEVEL for p in p_values)
        return data

    def _fairness_lines(self, employees):
        data = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        if data["winner_count"] == 0 or data["mean_winners"] is None:
            lines.append("No winners recorded yet. Run the lottery first.")
            return lines

        lines.append(f"Total winners (wins counted): {data['winner_count']}")
        lines.append(
            f"Mean participation points - winners: {data['mean_winners']:.2f}, "
            f"overall: {data['mean_overall']:.2f}"
        )
        if data["z"] is not None:
            lines.append(f"Z-test (winners vs overall mean): z = {data['z']:.4f}, p-value = {data['z_p']:.4f}")
        else:
            lines.append("Z-test (winners vs overall mean): not computable (insufficient variation).")

        lines.append("Department winner ratios vs headcount ratios:")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Headcount%':>12}{'Winners':>9}{'Winner%':>10}")
        for code, count, ratio, won, won_ratio in data["departments"]:
            lines.append(
                f"  {code:<6}{count:>10}{ratio * 100:>11.2f}%{won:>9}{won_ratio * 100:>9.2f}%"
            )
        if data["chi2"] is not None:
            lines.append(
                f"Chi-square test (department ratios): χ² = {data['chi2']:.4f}, "
                f"df = {data['chi2_df']}, p-value = {data['chi2_p']:.4f}"
            )
        else:
            lines.append("Chi-square test (department ratios): not computable (fewer than 2 departments).")

        if data["consistent"] is None:
            lines.append("Conclusion: not enough data for a statistical conclusion.")
        elif data["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness (p > 0.05).")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05).")
        return lines
