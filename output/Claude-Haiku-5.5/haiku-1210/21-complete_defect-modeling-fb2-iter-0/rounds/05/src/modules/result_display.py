"""Result presentation: coloured winner listing, fairness report and TXT export."""

import datetime
import os

from modules.fairness import (
    FairnessCalculator,
    get_employee_id,
    get_employee_name,
    get_employee_points,
    get_employee_tenure,
    department_code_of,
)
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays and saves lottery results and fairness reports."""

    RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default.
    PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._calculator = FairnessCalculator()

    def set_results(self, results):
        """Store the draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = dict(results) if results else {}

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def display_results(self) -> None:
        """Print winners grouped by prize with prize-specific colours."""
        for line in self._build_results_lines(colorize=True):
            print(line)

    def _build_results_lines(self, colorize: bool):
        lines = ["===== 抽奖结果 ====="]
        if not self._results:
            lines.append("暂无抽奖结果。")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if colorize and position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position]

            lines.append(self._paint(f"--- {prize_name}（{len(winners)} 人） ---", color))
            if not winners:
                lines.append("  （本奖项未产生中奖者）")
                continue

            for index, winner in enumerate(winners, start=1):
                employee_id = get_employee_id(winner)
                text = (
                    f"  {index:>3}. {get_employee_name(winner)} | 工号：{employee_id} | "
                    f"部门：{department_code_of(employee_id)} | 积分：{get_employee_points(winner)} | "
                    f"工龄：{get_employee_tenure(winner)} 个月"
                )
                lines.append(self._paint(text, color))
        return lines

    def _paint(self, text: str, color: str) -> str:
        if not color:
            return text
        return f"{color}{text}{self.RESET}"

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._build_fairness_lines(employees)))

    def _build_fairness_lines(self, employees):
        report = self._calculator.compute(employees, self._results)
        alpha = FairnessCalculator.SIGNIFICANCE_LEVEL

        lines = [
            "===== Fairness Report =====",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Population size: {report.population_size}",
            f"Unique winners: {report.winner_count}",
            f"Overall mean participation points: {report.overall_mean_points:.4f}",
            f"Winners mean participation points: {report.winners_mean_points:.4f}",
            "",
            "Z-test (winners' mean points vs. overall mean):",
            f"  Z-score: {report.z_score:.4f}",
            f"  P-value (two-tailed): {report.p_value:.4f}",
        ]
        if report.note:
            lines.append(f"  Note: {report.note}")
        elif report.p_value < alpha:
            lines.append(
                f"  Conclusion: winners' mean points differ significantly from the overall mean (p < {alpha})."
            )
        else:
            lines.append(
                f"  Conclusion: no significant difference between winners' mean points and the overall mean (p >= {alpha})."
            )

        lines.append("")
        lines.append("Chi-squared test (department winners vs. department proportions):")
        lines.append(f"  Chi-squared statistic: {report.chi_square:.4f}")
        lines.append(f"  Degrees of freedom: {report.degrees_of_freedom}")
        lines.append(f"  P-value (upper tail): {report.chi_square_p_value:.4f}")
        if report.chi_square_note:
            lines.append(f"  Note: {report.chi_square_note}")
        elif report.chi_square_p_value < alpha:
            lines.append(
                f"  Conclusion: department winner distribution deviates significantly from proportions (p < {alpha})."
            )
        else:
            lines.append(
                f"  Conclusion: no significant deviation from department proportions (p >= {alpha})."
            )

        lines.append("")
        lines.append("Department winner ratios:")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>10}{'WinnerRatio':>14}{'Expected':>11}"
        )
        for ratio in report.department_ratios:
            lines.append(
                f"  {ratio.department_code:<6}{ratio.headcount:>10}"
                f"{ratio.proportion * 100:>11.2f}%{ratio.winner_count:>10}"
                f"{ratio.winner_ratio * 100:>13.2f}%{ratio.expected_winners:>11.2f}"
            )
        return lines

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees) -> str:
        """Return the full TXT report text: draw results plus fairness report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._build_results_lines(colorize=False))
        lines.append("")
        lines.extend(self._build_fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the report as lottery_result_YYYYMMDD_HHMMSS.txt in the current directory.

        If a file with that name already exists, a numeric suffix (_1, _2, ...) is
        appended so that every save produces a new file instead of overwriting one.
        Returns the absolute path of the saved file.
        """
        content = self.generate_report_content(employees)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"lottery_result_{timestamp}"
        path = f"{base_name}.txt"
        counter = 1
        while os.path.exists(path):
            path = f"{base_name}_{counter}.txt"
            counter += 1
        return self._file_utils.write_text(path, content)
