"""Result presentation, fairness report and TXT export."""

import datetime
import os

from utils.file_utils import FileUtils
from utils.stats import chi_square_test, z_test_mean


class ResultDisplay:
    """Displays draw results and fairness reports."""

    PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green
    RESET = "\033[0m"
    ALPHA = 0.05

    def __init__(self):
        self._results: dict = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results or {})

    # ------------------------------------------------------------ result view
    def display_results(self):
        """Print winners grouped by prize with colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS.get(index, "")
            reset = self.RESET if color else ""
            print(f"\n{color}=== {prize_name} ==={reset}")
            if not winners:
                print("No winners (draw terminated or no candidates).")
                continue
            print(self._table_header())
            for number, emp in enumerate(winners, 1):
                print(f"{color}{self._table_row(number, emp)}{reset}")

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    # ----------------------------------------------------------- text content
    def generate_report_content(self, employees) -> str:
        """Return the text content of the TXT report."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the TXT report to the current directory and return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename()
        path = os.path.join(os.getcwd(), filename)
        self._file_utils.write_text(path, content)
        return path

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _department(employee_id) -> str:
        return str(employee_id)[:2]

    @staticmethod
    def _table_header() -> str:
        return f"{'No.':<6}{'Name':<16}{'Employee ID':<14}{'Dept':<8}{'Points':<10}{'Tenure(mo)':<12}"

    def _table_row(self, number, emp) -> str:
        return (f"{number:<6}{str(emp['name']):<16}{str(emp['employee_id']):<14}"
                f"{self._department(emp['employee_id']):<8}{str(emp['score']):<10}{str(emp['tenure']):<12}")

    def _results_lines(self) -> list:
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self._results.items():
            lines.append("")
            lines.append(f"[{prize_name}]")
            if not winners:
                lines.append("No winners.")
                continue
            lines.append(self._table_header())
            for number, emp in enumerate(winners, 1):
                lines.append(self._table_row(number, emp))
        return lines

    @staticmethod
    def _verdict(p_value: float) -> str:
        if p_value > ResultDisplay.ALPHA:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness"

    def _compute_fairness(self, employees) -> dict:
        winners = [emp for winners_list in self._results.values() for emp in winners_list]
        total_employees = len(employees)
        total_wins = len(winners)

        all_scores = [float(emp["score"]) for emp in employees]
        win_scores = [float(emp["score"]) for emp in winners]
        overall_mean = sum(all_scores) / total_employees if total_employees else 0.0
        winner_mean = sum(win_scores) / total_wins if total_wins else 0.0
        z, p_z = z_test_mean(win_scores, all_scores)

        dept_counts: dict = {}
        for emp in employees:
            dept = self._department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        win_dept_counts: dict = {dept: 0 for dept in dept_counts}
        for emp in winners:
            dept = self._department(emp["employee_id"])
            win_dept_counts[dept] = win_dept_counts.get(dept, 0) + 1

        dept_rows = []
        observed = []
        expected = []
        for dept in sorted(dept_counts):
            share = dept_counts[dept] / total_employees
            exp = total_wins * share
            obs = win_dept_counts.get(dept, 0)
            dept_rows.append((dept, dept_counts[dept], share, exp, obs))
            observed.append(obs)
            expected.append(exp)
        chi2, p_chi, df = chi_square_test(observed, expected)

        return {
            "total_employees": total_employees,
            "total_wins": total_wins,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "z": z,
            "p_z": p_z,
            "dept_rows": dept_rows,
            "chi2": chi2,
            "p_chi": p_chi,
            "df": df,
        }

    def _fairness_lines(self, employees) -> list:
        data = self._compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Total employees: {data['total_employees']}",
            f"Total winning records: {data['total_wins']}",
        ]
        if data["total_wins"] == 0 or data["total_employees"] == 0:
            lines.append("No winners recorded; fairness tests were skipped.")
            return lines

        p_z = data["p_z"]
        p_chi = data["p_chi"]
        lines.extend([
            "",
            "[1] Participation points (Z-test)",
            f"Mean points of winners: {data['winner_mean']:.2f}",
            f"Overall mean points: {data['overall_mean']:.2f}",
            f"Z = {data['z']:.4f}, p-value = {p_z:.4f}",
            f"Result: {self._verdict(p_z)}",
            "",
            "[2] Department winner ratios (Chi-square test)",
            f"{'Dept':<8}{'Employees':<12}{'Share':<10}{'Expected':<12}{'Observed':<10}",
        ])
        for dept, count, share, exp, obs in data["dept_rows"]:
            lines.append(f"{dept:<8}{count:<12}{share * 100:>8.2f}%{exp:<12.2f}{obs:<10}")
        lines.extend([
            f"χ² = {data['chi2']:.4f}, df = {data['df']}, p-value = {p_chi:.4f}",
            f"Result: {self._verdict(p_chi)}",
            "",
        ])
        if p_z > self.ALPHA and p_chi > self.ALPHA:
            lines.append("Overall conclusion: Statistically consistent with randomness")
        else:
            lines.append("Overall conclusion: Not statistically consistent with randomness (p <= 0.05)")
        return lines
