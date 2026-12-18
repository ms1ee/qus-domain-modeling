"""Result presentation, fairness statistics and report generation."""

import datetime
import math
import sys
from collections import Counter

from utils.file_utils import FileUtils


ANSI_RESET = "\033[0m"
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, max(0.0, _gamma_cf(a, x)))


class ResultDisplay:
    """Displays draw results and fairness reports; saves TXT reports."""

    ALPHA = 0.05

    def __init__(self, file_utils: FileUtils = None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results: dict) -> None:
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------ result view
    def display_results(self, use_color: bool = None) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        if use_color is None:
            use_color = sys.stdout.isatty()
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            print(f"{color}=== {name}（{len(winners)} 人）==={reset}")
            if not winners:
                print("  （候选人不足，未抽出中奖者）")
            for position, winner in enumerate(winners, start=1):
                print(f"{color}{self._format_winner(position, winner)}{reset}")
            print()

    @staticmethod
    def _format_winner(index: int, winner: dict) -> str:
        dept = str(winner["employee_id"])[:2]
        return (
            f"  {index}. 姓名：{winner['name']} | 工号：{winner['employee_id']} | "
            f"部门：{dept} | 积分：{winner['score']} | 工龄：{winner['tenure']}个月"
        )

    # ---------------------------------------------------------- fairness report
    def display_fairness_report(self, employees: list) -> None:
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees: list) -> str:
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULTS",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=" * 60,
            "DRAW RESULTS",
            "=" * 60,
        ]
        if not self._results:
            lines.append("No draw results.")
        for name, winners in self._results.items():
            lines.append(f"[{name}] winners: {len(winners)}")
            if not winners:
                lines.append("  (Not enough candidates; no winners drawn)")
            for position, winner in enumerate(winners, start=1):
                lines.append(self._format_winner(position, winner))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list) -> str:
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_timestamp_filename(datetime.datetime.now())
        return self._file_utils.write_text(filename, content)

    def _unique_winners(self) -> list:
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _fairness_lines(self, employees: list) -> list:
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]
        winners = self._unique_winners()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Unique winners: {len(winners)}")
        if not employees or not winners:
            lines.append("Not enough data to run fairness tests.")
            return lines

        # Z-test: mean participation points of winners vs overall mean
        lines.append("")
        lines.append("[1] Z-test: participation points of winners vs overall mean")
        all_scores = [float(e["score"]) for e in employees]
        n_all = len(all_scores)
        mean_all = sum(all_scores) / n_all
        win_scores = [float(w["score"]) for w in winners]
        mean_win = sum(win_scores) / len(win_scores)
        if n_all > 1:
            variance = sum((x - mean_all) ** 2 for x in all_scores) / (n_all - 1)
        else:
            variance = 0.0
        sd_all = math.sqrt(variance)
        if sd_all > 0:
            z = (mean_win - mean_all) / (sd_all / math.sqrt(len(winners)))
            p_z = math.erfc(abs(z) / math.sqrt(2.0))
        else:
            z = 0.0
            p_z = 1.0
            lines.append("  Note: all employees have identical points; z = 0.")
        lines.append(f"  Mean points of winners: {mean_win:.4f}")
        lines.append(f"  Overall mean points:    {mean_all:.4f}")
        lines.append(f"  z = {z:.4f}, p-value = {p_z:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_z)}")

        # Chi-square: department winner ratios vs department proportions
        lines.append("")
        lines.append("[2] Chi-square test: department winner ratios vs department proportions")
        dept_total = Counter(str(e["employee_id"])[:2] for e in employees)
        dept_won = Counter(str(w["employee_id"])[:2] for w in winners)
        chi2 = 0.0
        for dept, count in sorted(dept_total.items()):
            expected = len(winners) * count / n_all
            observed = dept_won.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"  Dept {dept}: observed={observed}, expected={expected:.2f}, "
                f"proportion={count / n_all * 100:.2f}%"
            )
        df = len(dept_total) - 1
        if df >= 1:
            p_chi = _gammaincc(df / 2.0, chi2 / 2.0)
        else:
            p_chi = 1.0
            lines.append("  Note: only one department; test not applicable.")
        lines.append(f"  chi-square = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_chi)}")
        lines.append("=" * 60)
        return lines

    def _conclusion(self, p_value: float) -> str:
        if p_value > self.ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"
