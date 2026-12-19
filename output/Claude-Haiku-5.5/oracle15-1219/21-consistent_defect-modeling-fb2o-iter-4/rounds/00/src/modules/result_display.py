from datetime import datetime

from modules.statistics_tests import chi_square_goodness_of_fit, mean, z_test_mean
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # First: red, Second: blue, Third: green
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness"


class ResultDisplay:
    """Presents draw results, fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: dict prize name -> list of employees, as returned by execute_lottery."""
        self._results = {} if results is None else dict(results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize, using terminal colors for the first three prizes."""
        for line in self._results_lines(use_color=use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        lines, _ = self._build_fairness(employees)
        for line in lines:
            print(line)

    def generate_report_content(self, employees):
        """Return the text content of the TXT result file."""
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._results_lines(use_color=False))
        fairness_lines, _ = self._build_fairness(employees)
        lines.extend(fairness_lines)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report to a TXT file and return its path."""
        now = datetime.now()
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path(now=now)
        self._file_utils.write_text(path, content)
        return path

    def _flat_winners(self):
        winners = []
        for _, members in self._results.items():
            winners.extend(members)
        return winners

    def _results_lines(self, use_color):
        if not self._results:
            return ["No draw results available."]

        lines = []
        for position, (prize_name, members) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(members)} winner(s)) ==={reset}")
            if not members:
                lines.append("  (Draw terminated: not enough candidates)")
            for index, member in enumerate(members, start=1):
                department = member["employee_id"][:2]
                lines.append(
                    f"{color}  {index}. Name: {member['name']} | ID: {member['employee_id']} | "
                    f"Dept: {department} | Points: {member['score']} | "
                    f"Tenure: {member['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def _build_fairness(self, employees):
        """Return (lines, consistent) where consistent is None if no evaluation was possible."""
        lines = ["=== Fairness Report ==="]
        winners = self._flat_winners()

        if not employees or not winners:
            lines.append("Insufficient data for fairness evaluation (no employees or no winners).")
            return lines, None

        # Z-test on participation points: winners vs. overall population
        winner_scores = [float(m["score"]) for m in winners]
        population_scores = [float(e["score"]) for e in employees]
        z_score, p_z = z_test_mean(winner_scores, population_scores)
        lines.append("")
        lines.append("[Z-test: Mean participation points of winners vs. overall]")
        lines.append(f"  Overall mean points : {mean(population_scores):.4f}")
        lines.append(f"  Winners mean points : {mean(winner_scores):.4f}")
        lines.append(f"  Z-score             : {z_score:.4f}")
        lines.append(f"  p-value             : {p_z:.4f}")

        # Chi-square test on department winner ratios vs. department proportions
        total = len(employees)
        headcount = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            headcount[dept] = headcount.get(dept, 0) + 1
        winner_counts = {dept: 0 for dept in headcount}
        for member in winners:
            dept = member["employee_id"][:2]
            winner_counts[dept] = winner_counts.get(dept, 0) + 1

        departments = sorted(headcount)
        observed = [winner_counts[d] for d in departments]
        n_winners = len(winners)
        expected = [n_winners * headcount[d] / total for d in departments]
        chi_value, dof, p_chi = chi_square_goodness_of_fit(observed, expected)

        lines.append("")
        lines.append("[Chi-square test: Department winner ratios vs. department proportions]")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Dept %':>10}{'Winners':>10}{'Expected':>12}{'Win %':>10}")
        for dept, obs, exp in zip(departments, observed, expected):
            dept_pct = headcount[dept] / total * 100
            win_pct = obs / n_winners * 100
            lines.append(
                f"  {dept:<6}{headcount[dept]:>10}{dept_pct:>9.2f}%{obs:>10}{exp:>12.2f}{win_pct:>9.2f}%"
            )
        lines.append(f"  Chi-square value    : {chi_value:.4f}")
        lines.append(f"  Degrees of freedom  : {dof}")
        lines.append(f"  p-value             : {p_chi:.4f}")

        consistent = p_z > SIGNIFICANCE_LEVEL and p_chi > SIGNIFICANCE_LEVEL
        lines.append("")
        lines.append(f"Conclusion: {CONSISTENT_TEXT if consistent else INCONSISTENT_TEXT}")
        return lines, consistent
