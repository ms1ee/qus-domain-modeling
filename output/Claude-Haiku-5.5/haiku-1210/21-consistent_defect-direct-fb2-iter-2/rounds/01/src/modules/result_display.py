"""Result presentation, fairness verification and report export."""

import math
import statistics
from collections import Counter, OrderedDict
from datetime import datetime
from typing import Dict, List, Optional

from utils.file_utils import FileUtils


COLOR_CODES = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
COLOR_RESET = "\033[0m"
ALPHA = 0.05


def _department_of(employee: Dict) -> str:
    return str(employee["employee_id"])[:2]


def _chi2_survival(chi2: float, df: int) -> float:
    """P(X >= chi2) for chi-square distribution with df degrees of freedom."""
    return _gammaincc(df / 2.0, chi2 / 2.0)


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return max(0.0, min(1.0, math.exp(log_prefactor) * h))


def _verdict(p_value: Optional[float]) -> str:
    if p_value is None:
        return "Not applicable"
    if p_value > ALPHA:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self, file_utils: Optional[FileUtils] = None):
        self._results: Dict[str, List[Dict]] = {}
        self._file_utils = file_utils or FileUtils()

    def set_results(self, results) -> None:
        """Store the draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = OrderedDict(results or {})

    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colors."""
        print("\n".join(self._render_results(use_color=True)))

    def display_fairness_report(self, employees: List[Dict]) -> None:
        """Print the fairness report in English."""
        print(self._fairness_text(employees))

    def generate_report_content(self, employees: List[Dict]) -> str:
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._render_results(use_color=False))
        lines.append(self._fairness_text(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[Dict]) -> str:
        """Save the report to a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_result_filename()
        return self._file_utils.write_text(filename, content)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def _render_results(self, use_color: bool) -> List[str]:
        if not self._results:
            return ["No draw results available."]

        lines: List[str] = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = COLOR_CODES[index] if use_color and index < len(COLOR_CODES) else ""
            reset = COLOR_RESET if color else ""
            lines.append(f"{color}=== {prize_name}（共 {len(winners)} 人）==={reset}")
            if not winners:
                lines.append("  （无中奖者）")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {position}. {winner['name']} | 工号 {winner['employee_id']} | "
                    f"部门 {_department_of(winner)} | 积分 {winner['score']} | "
                    f"工龄 {winner['tenure']} 个月{reset}"
                )
            lines.append("")
        return lines

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _all_winners(self) -> List[Dict]:
        return [winner for winners in self._results.values() for winner in winners]

    def _fairness_text(self, employees: List[Dict]) -> str:
        winners = self._all_winners()
        scores = [float(e["score"]) for e in employees]
        n_employees = len(employees)
        n_winners = len(winners)

        lines = ["", "=== Fairness Report ===",
                 f"Total employees: {n_employees}",
                 f"Total winner entries: {n_winners}"]

        if n_employees == 0:
            lines.append("No employee data available.")
            return "\n".join(lines)

        # Z-test on participation points
        overall_mean = statistics.fmean(scores)
        lines.append("")
        lines.append("[Z-test: mean participation points of winners vs overall mean]")
        lines.append(f"  Overall mean points: {overall_mean:.4f}")
        p_z: Optional[float] = None
        if n_winners == 0:
            lines.append("  No winners to test.")
        else:
            winner_mean = statistics.fmean(float(w["score"]) for w in winners)
            lines.append(f"  Winners mean points: {winner_mean:.4f}")
            sigma = statistics.pstdev(scores) if n_employees > 1 else 0.0
            if sigma == 0:
                lines.append("  Z-test not applicable (no variance in points).")
            else:
                z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(n_winners))
                p_z = math.erfc(abs(z_value) / math.sqrt(2.0))
                lines.append(f"  Z = {z_value:.4f}")
                lines.append(f"  p-value = {p_z:.4f}")
        lines.append(f"  Verdict: {_verdict(p_z)}")

        # Chi-square test on department ratios
        dept_total = Counter(_department_of(e) for e in employees)
        dept_won = Counter(_department_of(w) for w in winners)
        lines.append("")
        lines.append("[Chi-square test: department winner ratio vs department proportion]")
        lines.append(f"  {'Dept':<6}{'Staff':>8}{'Share':>10}{'Winners':>10}{'Expected':>12}")
        chi2 = 0.0
        for dept in sorted(dept_total):
            share = dept_total[dept] / n_employees
            expected = share * n_winners
            observed = dept_won.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"  {dept:<6}{dept_total[dept]:>8}{share * 100:>9.2f}%"
                f"{observed:>10}{expected:>12.2f}"
            )

        df = len(dept_total) - 1
        p_chi: Optional[float] = None
        if n_winners == 0:
            lines.append("  No winners to test.")
        elif df <= 0:
            lines.append("  Chi-square test not applicable (only one department).")
        else:
            p_chi = _chi2_survival(chi2, df)
            lines.append(f"  chi2 = {chi2:.4f}")
            lines.append(f"  degrees of freedom = {df}")
            lines.append(f"  p-value = {p_chi:.4f}")
        lines.append(f"  Verdict: {_verdict(p_chi)}")

        # Overall conclusion
        tested = [p for p in (p_z, p_chi) if p is not None]
        lines.append("")
        if not tested:
            overall = "Not available (insufficient winner data for testing)"
        elif all(p > ALPHA for p in tested):
            overall = "Statistically consistent with randomness"
        else:
            overall = "Not statistically consistent with randomness (at least one test p <= 0.05)"
        lines.append(f"Overall conclusion: {overall}")
        return "\n".join(lines)
