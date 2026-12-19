"""Result presentation, fairness reporting and TXT export."""

import datetime

from modules.fairness import FairnessAnalyzer, department_of
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays lottery results and fairness reports and saves them to TXT files."""

    COLOR_RED = "\033[91m"
    COLOR_BLUE = "\033[94m"
    COLOR_GREEN = "\033[92m"
    COLOR_RESET = "\033[0m"
    PRIZE_COLORS = (COLOR_RED, COLOR_BLUE, COLOR_GREEN)

    ALPHA = 0.05

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._files = FileUtils()

    def set_results(self, results):
        """Store the draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = dict(results) if results else {}

    # ------------------------------------------------------------- results view
    def display_results(self, use_color: bool = True) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        print("\n========== 抽奖结果 ==========")
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""
            reset = self.COLOR_RESET if color and use_color else ""
            start = color if use_color else ""
            print(f"{start}[{prize_name}] 共 {len(winners)} 人{reset}")
            if not winners:
                print(f"{start}  (无中奖者，抽奖已终止或候选人不足){reset}")
            for i, e in enumerate(winners, start=1):
                print(
                    f"{start}  {i}. 姓名：{e['name']}  工号：{e['employee_id']}  "
                    f"部门：{department_of(e)}  积分：{e['score']}  在司月数：{e['tenure']}{reset}"
                )
        print("==============================")

    # ------------------------------------------------------------ fairness
    def _fairness_lines(self, employees) -> list:
        evaluation = self._analyzer.evaluate(self._results, employees)
        lines = ["=== Fairness Report ==="]
        if evaluation is None:
            lines.append("No winners to evaluate.")
            return lines

        z = evaluation["z"]
        chi = evaluation["chi"]
        lines.append(f"Unique winners evaluated: {len(evaluation['winners'])}")
        lines.append("")
        lines.append("[Z-test: mean participation points of winners vs overall mean]")
        lines.append(f"  Winners' mean points : {z['winner_mean']:.4f}")
        lines.append(f"  Overall mean points  : {z['overall_mean']:.4f}")
        lines.append(f"  z-statistic          : {z['z']:.4f}")
        lines.append(f"  p-value              : {z['p']:.4f}")
        lines.append(f"  Result               : {self._verdict(z['p'])}")
        lines.append("")
        lines.append("[Chi-square test: department winner ratio vs department proportion]")
        lines.append(f"  chi2 value           : {chi['chi2']:.4f}")
        lines.append(f"  degrees of freedom   : {chi['df']}")
        lines.append(f"  p-value              : {chi['p']:.4f}")
        lines.append(f"  Result               : {self._verdict(chi['p'])}")
        lines.append("")
        lines.append("  Dept | Headcount | Dept share | Winners | Winner ratio | Expected")
        for row in chi["rows"]:
            lines.append(
                f"  {row['department']:<4} | {row['headcount']:>9} | {row['share'] * 100:>9.2f}% | "
                f"{row['observed']:>7} | {row['winner_ratio'] * 100:>11.2f}% | {row['expected']:>8.2f}"
            )
        lines.append("")
        overall = "Statistically consistent with randomness" if evaluation["consistent"] \
            else "Statistically inconsistent with randomness"
        lines.append(f"Overall conclusion: {overall}")
        return lines

    def _verdict(self, p: float) -> str:
        if p > self.ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        if not self._results:
            print("No draw results available. Run a lottery first.")
            return
        print("\n".join(self._fairness_lines(employees)))

    # -------------------------------------------------------------- export
    def generate_report_content(self, employees) -> str:
        """Build the plain-text content of the TXT report."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("(no draw results)")
        for index, (prize_name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"[{prize_name}] winners: {len(winners)}")
            if not winners:
                lines.append("  (no winners drawn)")
            for i, e in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. Name: {e['name']} | ID: {e['employee_id']} | Dept: {department_of(e)} | "
                    f"Points: {e['score']} | Tenure (months): {e['tenure']}"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        lines.append("")
        return "\n".join(lines)

    def save_report(self, employees) -> str:
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt in the current directory.

        Returns the absolute path of the saved file.
        """
        content = self.generate_report_content(employees)
        filename = self._files.timestamped_filename()
        path = self._files.build_output_path(".", filename)
        return self._files.write_text(path, content)
