"""Result visualization, fairness report generation and result file export."""

import math
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, mean, sample_std, two_sided_p_from_z


class ResultDisplay:
    """Displays draw results and fairness reports, and exports them as TXT."""

    ALPHA = 0.05
    RESET_COLOR = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default.
    PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
    CONSISTENT_TEXT = "Statistically consistent with randomness"
    INCONSISTENT_TEXT = "Not statistically consistent with randomness"

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}

    def set_results(self, results):
        """results: dict prize name -> list of employee dicts (as returned by execute_lottery)."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors."""
        if not self._results:
            print("No draw results available.")
            return
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the plain-text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path(datetime.now())
        self._file_utils.write_text(path, content)
        return path

    # ----- result presentation -------------------------------------------------

    @staticmethod
    def department_of(employee):
        return employee["employee_id"][:2]

    def _result_lines(self, colored):
        lines = []
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if colored and position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position]
            reset = self.RESET_COLOR if color else ""

            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners drawn for this prize.{reset}")
            else:
                lines.append(
                    f"{color}{'No.':>4}  {'Name':<12}  {'Employee ID':<12}  {'Dept':<5}  "
                    f"{'Points':>7}  {'Tenure(m)':>9}{reset}"
                )
                for index, employee in enumerate(winners, start=1):
                    lines.append(
                        f"{color}{index:>4}  {employee['name']:<12}  {employee['employee_id']:<12}  "
                        f"{self.department_of(employee):<5}  {employee['score']:>7}  "
                        f"{employee['tenure']:>9}{reset}"
                    )
            lines.append("")
        return lines

    # ----- fairness analysis ---------------------------------------------------

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for employee in winners:
                unique.setdefault(employee["employee_id"], employee)
        return list(unique.values())

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners available for fairness analysis.")
            return lines

        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Unique winners: {len(winners)}")
        lines.append("")

        # Test 1: Z-test on participation points.
        all_scores = [employee["score"] for employee in employees]
        winner_scores = [employee["score"] for employee in winners]
        overall_mean = mean(all_scores)
        overall_std = sample_std(all_scores)
        n = len(winner_scores)
        if n == 0 or overall_std == 0 or len(all_scores) < 2:
            z_stat = 0.0
            p_value_z = 1.0
        else:
            z_stat = (mean(winner_scores) - overall_mean) / (overall_std / math.sqrt(n))
            p_value_z = two_sided_p_from_z(z_stat)

        lines.append("Test 1: Participation points of winners vs. overall mean (Z-test)")
        lines.append(f"  Overall mean points: {overall_mean:.4f}")
        lines.append(f"  Winners mean points: {mean(winner_scores):.4f}")
        lines.append(f"  Z statistic: {z_stat:.4f}")
        lines.append(f"  p-value: {p_value_z:.4f}")
        lines.append(f"  Result: {self._consistency_text(p_value_z)}")
        lines.append("")

        # Test 2: Chi-square test on department winner ratios.
        headcount = {}
        for employee in employees:
            code = self.department_of(employee)
            headcount[code] = headcount.get(code, 0) + 1
        winner_counts = {code: 0 for code in headcount}
        for employee in winners:
            winner_counts[self.department_of(employee)] = winner_counts.get(self.department_of(employee), 0) + 1

        total_employees = len(employees)
        total_winners = len(winners)
        departments = sorted(headcount)
        chi_square = 0.0
        table_lines = []
        for code in departments:
            expected = total_winners * headcount[code] / total_employees
            observed = winner_counts.get(code, 0)
            if expected > 0:
                chi_square += (observed - expected) ** 2 / expected
            table_lines.append(
                f"  Department {code}: headcount ratio {headcount[code] / total_employees * 100:.2f}%, "
                f"winner ratio {observed / total_winners * 100:.2f}%, "
                f"observed {observed}, expected {expected:.2f}"
            )

        df = len(departments) - 1
        if df <= 0:
            p_value_chi = 1.0
            chi_square = 0.0
        else:
            p_value_chi = chi_square_sf(chi_square, df)

        lines.append("Test 2: Department-wise winner ratios vs. department proportions (Chi-square test)")
        lines.extend(table_lines)
        lines.append(f"  Chi-square (χ²) value: {chi_square:.4f}")
        lines.append(f"  Degrees of freedom: {max(df, 0)}")
        lines.append(f"  p-value: {p_value_chi:.4f}")
        lines.append(f"  Result: {self._consistency_text(p_value_chi)}")
        lines.append("")

        overall_consistent = p_value_z > self.ALPHA and p_value_chi > self.ALPHA
        lines.append(
            "Overall conclusion: "
            + (self.CONSISTENT_TEXT if overall_consistent else self.INCONSISTENT_TEXT)
        )
        return lines

    def _consistency_text(self, p_value):
        if p_value > self.ALPHA:
            return self.CONSISTENT_TEXT
        return self.INCONSISTENT_TEXT
