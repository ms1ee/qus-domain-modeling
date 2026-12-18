"""Result presentation, fairness reporting and TXT export."""

from __future__ import annotations

import datetime
import math
import os
import statistics
from collections import Counter, OrderedDict

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, normal_two_sided_p
from modules.employee_manager import EmployeeManager

SIGNIFICANCE_LEVEL = 0.05
RESET_CODE = "\033[0m"
COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}
PRIZE_COLOR_ORDER = ["red", "blue", "green"]
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness"


class ResultDisplay:
    """Displays draw results, computes the fairness report and saves TXT files."""

    def __init__(self) -> None:
        self._results: OrderedDict[str, list[dict]] = OrderedDict()
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        self._results = OrderedDict(
            (name, list(members)) for name, members in results.items()
        )

    def get_display_color(self, prize_index: int) -> str:
        if prize_index < len(PRIZE_COLOR_ORDER):
            return PRIZE_COLOR_ORDER[prize_index]
        return "default"

    # ---------------------------------------------------------- result output
    def display_results(self, use_color: bool = True) -> None:
        if not self._results:
            print("No draw results available.")
            return
        print("\n".join(self._result_lines(colored=use_color)))

    def _result_lines(self, colored: bool) -> list[str]:
        lines: list[str] = []
        for prize_index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.get_display_color(prize_index)
            code = COLOR_CODES[color] if colored else ""
            reset = RESET_CODE if colored and code else ""
            lines.append(f"{code}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners: draw was terminated or not performed)")
            for idx, winner in enumerate(winners, start=1):
                dept = EmployeeManager.department_of(winner["employee_id"])
                lines.append(
                    f"{code}  {idx}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {dept} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    # ---------------------------------------------------------- fairness logic
    def _unique_winners(self) -> list[dict]:
        seen: set[str] = set()
        unique: list[dict] = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _compute_fairness(self, employees: list[dict]) -> dict:
        total_n = len(employees)
        scores = [e["score"] for e in employees]
        overall_mean = sum(scores) / total_n if total_n else 0.0
        winners = self._unique_winners()
        n_w = len(winners)

        info = {
            "total": total_n,
            "winners": n_w,
            "overall_mean": overall_mean,
            "evaluated": n_w > 0 and total_n > 0,
        }
        if not info["evaluated"]:
            return info

        # Test 1: Z-test of winners' mean participation points vs overall mean.
        # sigma is the population standard deviation of all employees' points.
        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / n_w
        sigma = statistics.pstdev(scores) if total_n > 1 else 0.0
        if sigma == 0:
            z_stat = 0.0
            z_p = 1.0
        else:
            z_stat = (winner_mean - overall_mean) / (sigma / math.sqrt(n_w))
            z_p = normal_two_sided_p(z_stat)
        info.update(
            {
                "winner_mean": winner_mean,
                "z": z_stat,
                "z_p": z_p,
                "z_consistent": z_p > SIGNIFICANCE_LEVEL,
            }
        )

        # Test 2: Chi-square test of department winner counts vs department proportions.
        dept_total = Counter(EmployeeManager.department_of(e["employee_id"]) for e in employees)
        dept_win = Counter(EmployeeManager.department_of(w["employee_id"]) for w in winners)
        chi2 = 0.0
        rows = []
        for code in sorted(dept_total):
            headcount = dept_total[code]
            proportion = headcount / total_n
            expected = n_w * proportion
            observed = dept_win.get(code, 0)
            rows.append(
                {
                    "code": code,
                    "headcount": headcount,
                    "proportion": proportion,
                    "observed": observed,
                    "ratio": observed / n_w,
                    "expected": expected,
                }
            )
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
        df = len(dept_total) - 1
        chi_p = chi_square_sf(chi2, df) if df > 0 else 1.0
        info.update(
            {
                "rows": rows,
                "chi2": chi2,
                "df": df,
                "chi_p": chi_p,
                "chi_consistent": chi_p > SIGNIFICANCE_LEVEL,
            }
        )
        return info

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        f = self._compute_fairness(employees)
        lines = [
            "=" * 64,
            "FAIRNESS REPORT",
            "=" * 64,
            f"Total employees: {f['total']}",
            f"Total unique winners: {f['winners']}",
        ]
        if not f["evaluated"]:
            lines.append("No winners were drawn; fairness tests were not performed.")
            return lines

        overall_text = (
            CONSISTENT_TEXT
            if f["z_consistent"] and f["chi_consistent"]
            else INCONSISTENT_TEXT
        )
        lines += [
            f"Overall mean participation points: {f['overall_mean']:.4f}",
            f"Winners mean participation points: {f['winner_mean']:.4f}",
            "",
            "[Test 1] Z-test: winners' mean participation points vs overall mean",
            f"  z = {f['z']:.4f}, p-value = {f['z_p']:.4f}",
            "  Conclusion: "
            + (CONSISTENT_TEXT if f["z_consistent"] else INCONSISTENT_TEXT),
            "",
            "[Test 2] Chi-square test: department winner ratios vs department proportions",
            f"  Chi-square (χ²) = {f['chi2']:.4f}, df = {f['df']}, p-value = {f['chi_p']:.4f}",
            "  Department | Headcount | Proportion | Winners | Winner Ratio | Expected Winners",
        ]
        for row in f["rows"]:
            lines.append(
                f"  {row['code']:<10} | {row['headcount']:>9} | "
                f"{row['proportion'] * 100:>9.2f}% | {row['observed']:>7} | "
                f"{row['ratio'] * 100:>10.2f}% | {row['expected']:>16.2f}"
            )
        lines += [
            "  Conclusion: "
            + (CONSISTENT_TEXT if f["chi_consistent"] else INCONSISTENT_TEXT),
            "",
            f"Overall conclusion (significance level {SIGNIFICANCE_LEVEL}): {overall_text}",
        ]
        return lines

    # --------------------------------------------------------------- outputs
    def display_fairness_report(self, employees: list[dict]) -> None:
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees: list[dict]) -> str:
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        if self._results:
            lines += self._result_lines(colored=False)
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename()
        path = os.path.abspath(filename)
        self._file_utils.write_text(path, content)
        return path
