"""Result presentation, fairness evaluation and report export."""

import sys
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_goodness_of_fit, one_sample_t_test


RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green
SIGNIFICANCE_LEVEL = 0.05
REPORT_PREFIX = "lottery_report"


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._use_color = sys.stdout.isatty()

    # ------------------------------------------------------------ results
    def set_results(self, results: dict) -> None:
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self) -> None:
        if not self._results:
            print("暂无抽奖结果。")
            return
        for line in self._result_lines(use_color=self._use_color):
            print(line)

    def _result_lines(self, use_color: bool) -> list[str]:
        lines: list[str] = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            lines.extend(self._format_group(index, prize_name, winners, use_color))
            lines.append("")
        return lines

    def _format_group(self, index: int, prize_name: str, winners: list[dict], use_color: bool) -> list[str]:
        color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
        reset = RESET_COLOR if color else ""
        lines = [f"{color}[{prize_name}] 中奖人数: {len(winners)}{reset}"]
        if not winners:
            lines.append(f"{color}  (无中奖者){reset}")
        for position, winner in enumerate(winners, start=1):
            lines.append(f"{color}  {position}. {self._format_winner(winner)}{reset}")
        return lines

    @staticmethod
    def _format_winner(winner: dict) -> str:
        department = winner["employee_id"][:2]
        return (
            f"{winner['name']} | 员工编号: {winner['employee_id']} | 部门: {department} | "
            f"参与积分: {winner['score']} | 工龄(月): {winner['tenure']}"
        )

    # ------------------------------------------------------------ fairness
    def display_fairness_report(self, employees: list[dict]) -> None:
        text, _ = self._build_fairness(employees)
        print(text)

    def _unique_winners(self) -> list[dict]:
        unique: dict[str, dict] = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _build_fairness(self, employees: list[dict]) -> tuple[str, bool]:
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
        ]
        winners = self._unique_winners()
        lines.append(f"Unique winners: {len(winners)}")

        if not employees:
            lines.append("No employee data available.")
            lines.append("Conclusion: NOT EVALUATED")
            return "\n".join(lines), False
        if not winners:
            lines.append("No winners to evaluate.")
            lines.append("Conclusion: NOT EVALUATED")
            return "\n".join(lines), False

        verdicts: list[bool] = []
        total = len(employees)

        # Test 1: one-sample t-test on participation points.
        overall_mean = sum(e["score"] for e in employees) / total
        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        lines.extend(
            [
                "",
                "Test 1: One-sample t-test",
                "  H0: mean participation points of winners equals the overall mean",
                f"  Overall mean points: {overall_mean:.2f}",
                f"  Winners mean points: {winner_mean:.2f}",
            ]
        )
        if len(winner_scores) < 2:
            lines.append("  Not applicable: at least 2 winners are required.")
        else:
            t_stat, df, p_value = one_sample_t_test(winner_scores, overall_mean)
            verdict = p_value >= SIGNIFICANCE_LEVEL
            verdicts.append(verdict)
            lines.append(f"  t = {t_stat:.4f}, df = {df}, p-value = {p_value:.4f}")
            lines.append(f"  Significance level: {SIGNIFICANCE_LEVEL}")
            lines.append(
                "  Result: no significant difference" if verdict
                else "  Result: significant difference detected"
            )

        # Test 2: chi-square goodness-of-fit on department distribution.
        headcount = Counter(e["employee_id"][:2] for e in employees)
        observed_counts = Counter(w["employee_id"][:2] for w in winners)
        codes = sorted(headcount)
        observed = [observed_counts.get(code, 0) for code in codes]
        expected = [len(winners) * headcount[code] / total for code in codes]

        lines.extend(
            [
                "",
                "Test 2: Chi-square goodness-of-fit",
                "  H0: department distribution of winners matches department headcount proportions",
                f"  {'Dept':<6} {'Headcount':>9} {'Ratio':>8} {'Expected':>10} {'Observed':>9}",
            ]
        )
        for code, observed_count, expected_count in zip(codes, observed, expected):
            ratio = headcount[code] / total
            lines.append(
                f"  {code:<6} {headcount[code]:>9} {ratio:>8.2%} {expected_count:>10.2f} {observed_count:>9}"
            )

        small_codes = [code for code, e in zip(codes, expected) if e < 5]
        if small_codes:
            lines.append(
                "  Note: expected count below 5 for departments "
                + ", ".join(small_codes)
                + "; the chi-square approximation may be less accurate."
            )

        if len(codes) < 2:
            lines.append("  Not applicable: only one department.")
        else:
            chi2, df, p_value = chi_square_goodness_of_fit(observed, expected)
            verdict = p_value >= SIGNIFICANCE_LEVEL
            verdicts.append(verdict)
            lines.append(f"  chi2 = {chi2:.4f}, df = {df}, p-value = {p_value:.4f}")
            lines.append(
                "  Result: no significant difference" if verdict
                else "  Result: significant difference detected"
            )

        is_reasonable = bool(verdicts) and all(verdicts)
        lines.append("")
        lines.append("Conclusion:")
        if not verdicts:
            lines.append("  NOT EVALUATED: insufficient data for statistical tests.")
        elif is_reasonable:
            lines.append(
                "  REASONABLE: no statistically significant deviation was detected "
                f"at the {SIGNIFICANCE_LEVEL} significance level."
            )
        else:
            lines.append(
                "  NOT REASONABLE: a statistically significant deviation was detected "
                f"at the {SIGNIFICANCE_LEVEL} significance level."
            )
            lines.append(
                "  Note: points- or tenure-weighted prizes favor higher values by design, "
                "so deviations for such prizes are expected."
            )
        return "\n".join(lines), is_reasonable

    # ------------------------------------------------------------ export
    def generate_report_content(self, employees: list[dict]) -> str:
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results.")
        else:
            lines.extend(self._result_lines(use_color=False))
        fairness_text, _ = self._build_fairness(employees)
        lines.append(fairness_text)
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        content = self.generate_report_content(employees)
        return FileUtils().save_timestamped_text(REPORT_PREFIX, content)
