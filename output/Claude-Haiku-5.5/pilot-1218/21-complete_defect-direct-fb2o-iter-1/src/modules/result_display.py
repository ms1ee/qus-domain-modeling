"""Result presentation, fairness verification and report generation."""

import math
import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


RESET = "\033[0m"
RED = "\033[91m"
BLUE = "\033[94m"
GREEN = "\033[92m"


def _format_winner(index: int, emp: dict) -> str:
    return (
        f"{index}. {emp['name']} | 工号 {emp['employee_id']} | "
        f"部门 {emp['employee_id'][:2]} | 参与积分 {emp['score']} | "
        f"工龄 {emp['tenure']}个月"
    )


def _gammaincc_upper(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    eps = 3e-14
    fpmin = 1e-300
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series representation for P(a, x); Q = 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p))

    # Continued fraction (modified Lentz) for Q(a, x)
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    q = math.exp(log_prefactor) * h
    return max(0.0, min(1.0, q))


def chi_square_sf(chi2: float, df: int) -> float:
    """Survival function (p-value) of the chi-squared distribution."""
    return _gammaincc_upper(df / 2.0, chi2 / 2.0)


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    ALPHA = 0.05

    def __init__(self):
        self.results = {}
        # Files are saved to the current working directory.
        self.file_utils = FileUtils(output_dir=".")

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    @staticmethod
    def _color_for(prize_name: str) -> str:
        lowered = prize_name.lower()
        if "一等奖" in prize_name or "first" in lowered:
            return RED
        if "二等奖" in prize_name or "second" in lowered:
            return BLUE
        if "三等奖" in prize_name or "third" in lowered:
            return GREEN
        return ""

    def display_results(self, use_color: bool = True):
        """Print winners grouped by prize with colors per prize tier."""
        if not self.results:
            print("暂无抽奖结果。")
            return
        print("\n========== 中奖结果 ==========")
        for prize, winners in self.results.items():
            color = self._color_for(prize) if use_color else ""
            reset = RESET if color else ""
            print(f"{color}=== {prize}（{len(winners)} 人）==={reset}")
            if not winners:
                print(f"{color}  （候选人不足，本奖项未抽出）{reset}")
            for idx, emp in enumerate(winners, 1):
                print(f"{color}  {_format_winner(idx, emp)}{reset}")
            print()

    # ----- Fairness -----

    @staticmethod
    def _mean(values: list) -> float:
        return sum(values) / len(values) if values else 0.0

    def _all_winners(self) -> list:
        return [w for winners in self.results.values() for w in winners]

    def _fairness_lines(self, employees: list) -> list:
        winners = self._all_winners()
        all_scores = [e["score"] for e in employees]
        n_all = len(all_scores)
        n_win = len(winners)

        overall_mean = self._mean(all_scores)
        overall_std = statistics.pstdev(all_scores) if n_all >= 1 else 0.0
        win_mean = self._mean([w["score"] for w in winners])

        lines = [
            "===== Fairness Report =====",
            f"Total employees: {n_all}",
            f"Total winning records: {n_win}",
            "",
            "Participation points (Z-test):",
            f"  Overall mean: {overall_mean:.4f}",
            f"  Winners' mean: {win_mean:.4f}",
        ]

        z_pass = None
        if n_win == 0:
            lines.append("  Z-test not computed: no winners.")
        elif n_all < 2 or overall_std == 0:
            lines.append("  Z-test not computed: no variance in overall points.")
        else:
            z = (win_mean - overall_mean) / (overall_std / math.sqrt(n_win))
            p_value = math.erfc(abs(z) / math.sqrt(2))  # two-sided
            z_pass = p_value >= self.ALPHA
            conclusion = (
                "no significant difference (fail to reject H0)"
                if z_pass
                else "significant difference (reject H0)"
            )
            lines.extend(
                [
                    f"  Z statistic: {z:.4f}",
                    f"  Two-sided p-value: {p_value:.4f}",
                    f"  Conclusion (alpha={self.ALPHA}): {conclusion}",
                ]
            )

        lines.extend(["", "Department comparison (winner share vs. employee share):"])
        dept_all = Counter(e["employee_id"][:2] for e in employees)
        dept_win = Counter(w["employee_id"][:2] for w in winners)
        header = f"  {'Dept':<8}{'Employees':>10}{'Emp%':>10}{'Winners':>10}{'Win%':>10}{'Diff':>10}"
        lines.append(header)
        chi2 = 0.0
        for dept in sorted(set(dept_all) | set(dept_win)):
            emp_count = dept_all.get(dept, 0)
            win_count = dept_win.get(dept, 0)
            emp_ratio = emp_count / n_all * 100 if n_all else 0.0
            win_ratio = win_count / n_win * 100 if n_win else 0.0
            diff = win_ratio - emp_ratio
            lines.append(
                f"  {dept:<8}{emp_count:>10}{emp_ratio:>9.2f}%{win_count:>10}"
                f"{win_ratio:>9.2f}%{diff:>+9.2f}%"
            )
            if n_all and n_win:
                expected = n_win * emp_count / n_all
                if expected > 0:
                    chi2 += (win_count - expected) ** 2 / expected

        lines.append("")
        lines.append("Chi-squared goodness-of-fit test (winner dept distribution vs. employee dept proportions):")
        k = len(dept_all)
        df = k - 1
        chi_pass = None
        if n_win == 0:
            lines.append("  Chi-squared test not computed: no winners.")
        elif df < 1:
            lines.append("  Chi-squared test not computed: only one department.")
        else:
            p_chi = chi_square_sf(chi2, df)
            chi_pass = p_chi >= self.ALPHA
            conclusion = (
                "no significant difference (fail to reject H0)"
                if chi_pass
                else "significant difference (reject H0)"
            )
            lines.extend(
                [
                    f"  Chi-squared statistic: {chi2:.4f}",
                    f"  Degrees of freedom: {df}",
                    f"  p-value: {p_chi:.4f}",
                    f"  Conclusion (alpha={self.ALPHA}): {conclusion}",
                ]
            )

        lines.append("")
        if z_pass is None or chi_pass is None:
            verdict = "NOT COMPUTABLE (insufficient data for a statistical verdict)"
        elif z_pass and chi_pass:
            verdict = "PASS (draw is statistically consistent with randomness)"
        else:
            verdict = "FAIL (draw shows statistically significant deviation)"
        lines.append(f"Randomness verdict: {verdict}")
        lines.append("===========================")
        return lines

    def display_fairness_report(self, employees):
        if not self.results:
            print("No draw results available; fairness report cannot be generated.")
            return
        for line in self._fairness_lines(employees):
            print(line)

    def _results_lines(self) -> list:
        lines = ["===== Draw Results ====="]
        if not self.results:
            lines.append("No draw results.")
        for prize, winners in self.results.items():
            lines.append(f"[{prize}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (insufficient candidates; prize not drawn)")
            for idx, emp in enumerate(winners, 1):
                lines.append("  " + _format_winner(idx, emp))
            lines.append("")
        return lines

    def generate_report_content(self, employees) -> str:
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._results_lines())
        if self.results:
            lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save draw results and fairness report as two TXT files.

        Returns the path of the fairness report file.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        generated = f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        results_text = "\n".join(
            ["Cheng Qingdao District 1 Lottery - Draw Results", generated, ""]
            + self._results_lines()
        ) + "\n"
        self.file_utils.write_text(f"draw_results_{timestamp}.txt", results_text)

        report_text = "\n".join(
            ["Cheng Qingdao District 1 Lottery - Fairness Report", generated, ""]
            + (self._fairness_lines(employees) if self.results else ["No draw results."])
        ) + "\n"
        return self.file_utils.write_text(f"fairness_report_{timestamp}.txt", report_text)
