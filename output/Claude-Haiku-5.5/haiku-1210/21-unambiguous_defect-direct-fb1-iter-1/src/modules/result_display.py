"""Result presentation, fairness analysis and report generation."""

from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional

from utils.console import colorize, format_table, prize_color
from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_gof, mean, one_sample_t_test

ALPHA = 0.05


def _department(employee_id: str) -> str:
    return str(employee_id)[:2]


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self._results: Dict[str, List[Dict[str, Any]]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results: Dict[str, List[Dict[str, Any]]]) -> None:
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {
            name: [dict(w) for w in winners] for name, winners in results.items()
        }

    def has_results(self) -> bool:
        return bool(self._results)

    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize terminal colors."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        headers = ["序号", "姓名", "工号", "部门", "积分", "工龄(月)"]
        for index, (name, winners) in enumerate(self._results.items()):
            color = prize_color(index)
            print(colorize(f"=== {name}（{len(winners)} 人）===", color))
            if not winners:
                print(colorize("  （无中奖者）", color))
                print()
                continue
            rows = [
                [i, w["name"], w["employee_id"], _department(w["employee_id"]),
                 w["score"], w["tenure"]]
                for i, w in enumerate(winners, start=1)
            ]
            for line in format_table(headers, rows).splitlines():
                print(colorize(line, color))
            print()

    def display_fairness_report(self, employees: List[Dict[str, Any]]) -> None:
        """Print the fairness report in English."""
        print(self.generate_report_content(employees))

    def generate_report_content(self, employees: List[Dict[str, Any]]) -> str:
        """Build the full text of the results and fairness report."""
        lines: List[str] = []
        lines.append("=" * 70)
        lines.append("Cheng Qingdao District 1 Lottery - Results & Fairness Report")
        lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 70)
        lines.extend(self._winners_section())
        lines.extend(self._fairness_section(employees))
        lines.append("")
        lines.append("=" * 70)
        lines.append("End of report")
        lines.append("=" * 70)
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[Dict[str, Any]]) -> str:
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("lottery_report", "txt")
        return self._file_utils.write_text(path, content)

    def _winners_section(self) -> List[str]:
        lines = ["", "SECTION 1: WINNERS BY PRIZE", ""]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        headers = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]
        for name, winners in self._results.items():
            lines.append(f"[{name}] - {len(winners)} winner(s)")
            if winners:
                rows = [
                    [i, w["name"], w["employee_id"], _department(w["employee_id"]),
                     w["score"], w["tenure"]]
                    for i, w in enumerate(winners, start=1)
                ]
                lines.extend(format_table(headers, rows).splitlines())
            else:
                lines.append("  (no winners)")
            lines.append("")
        return lines

    def _unique_winners(self) -> List[Dict[str, Any]]:
        unique: Dict[str, Dict[str, Any]] = {}
        for winners in self._results.values():
            for w in winners:
                unique.setdefault(str(w["employee_id"]), w)
        return list(unique.values())

    def _fairness_section(self, employees: List[Dict[str, Any]]) -> List[str]:
        lines = ["", f"SECTION 2: FAIRNESS ANALYSIS (significance level alpha = {ALPHA})", ""]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners; fairness analysis is not applicable.")
            return lines

        population_size = len(employees)
        lines.append(f"Population size: {population_size}")
        lines.append(f"Unique winners: {len(winners)}")
        lines.append("")

        # 2.1 Participation points: one-sample t-test against the overall mean.
        lines.append("2.1 Participation points (one-sample t-test)")
        population_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(w["score"]) for w in winners]
        overall_mean = mean(population_scores)
        winner_mean = mean(winner_scores)
        lines.append(f"  Overall mean points: {overall_mean:.2f}")
        lines.append(f"  Winners mean points: {winner_mean:.2f}")
        t_result = one_sample_t_test(winner_scores, overall_mean)
        points_ok: Optional[bool] = None
        if t_result is None:
            lines.append("  Not enough winners (at least 2 required) for the t-test.")
        else:
            t_stat, p_value, df = t_result
            points_ok = p_value >= ALPHA
            lines.append(f"  t({df}) = {t_stat:.4f}, two-sided p-value = {p_value:.4f}")
            verdict = ("no significant difference from the overall mean"
                       if points_ok else "significant difference from the overall mean")
            lines.append(f"  Conclusion: {verdict}")
        lines.append("")

        # 2.2 Department winner ratios: chi-square goodness-of-fit.
        lines.append("2.2 Department representation (chi-square goodness-of-fit)")
        pop_counts = Counter(_department(e["employee_id"]) for e in employees)
        win_counts = Counter(_department(w["employee_id"]) for w in winners)
        departments = sorted(pop_counts)
        n_winners = len(winners)

        rows = []
        observed_list = []
        expected_list = []
        small_expected = False
        for dept in departments:
            pop_ratio = pop_counts[dept] / population_size
            observed = win_counts.get(dept, 0)
            expected = n_winners * pop_ratio
            observed_list.append(observed)
            expected_list.append(expected)
            if expected < 5:
                small_expected = True
            rows.append([
                dept,
                pop_counts[dept],
                f"{pop_ratio * 100:.2f}%",
                observed,
                f"{observed / n_winners * 100:.2f}%",
                f"{expected:.2f}",
            ])
        lines.extend(format_table(
            ["Dept", "Headcount", "Dept share", "Winners", "Winner share", "Expected"],
            rows,
        ).splitlines())
        lines.append("")

        chi_result = chi_square_gof(observed_list, expected_list)
        dept_ok: Optional[bool] = None
        if chi_result is None:
            lines.append("  Only one department present; chi-square test is not applicable.")
        else:
            chi2, df, p_value = chi_result
            dept_ok = p_value >= ALPHA
            lines.append(f"  chi2({df}) = {chi2:.4f}, p-value = {p_value:.4f}")
            verdict = ("winner distribution is consistent with department proportions"
                       if dept_ok else "winner distribution deviates from department proportions")
            lines.append(f"  Conclusion: {verdict}")
            if small_expected:
                lines.append("  Note: some expected counts are below 5; "
                             "the chi-square approximation may be unreliable.")
        lines.append("")

        # Overall verdict.
        checks = [c for c in (points_ok, dept_ok) if c is not None]
        if not checks:
            overall = "INCONCLUSIVE - insufficient data for statistical testing."
            mark = "Inconclusive"
        elif all(checks):
            overall = ("REASONABLE - no statistically significant deviation detected "
                       f"(alpha = {ALPHA}).")
            mark = "Reasonable"
        else:
            overall = ("ATTENTION - a statistically significant deviation was detected; "
                       "please review the draw.")
            mark = "Not reasonable (attention required)"
        lines.append(f"Fairness verdict: {mark}")
        lines.append(f"Overall result: {overall}")
        return lines
