"""Result presentation, fairness verification and report generation."""

from __future__ import annotations

import datetime
import math
from collections import Counter
from typing import Dict, List, Optional

from utils.file_utils import FileUtils

RESET = "\033[0m"
COLOR_BY_POSITION = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green


def _department(employee_id: str) -> str:
    return str(employee_id)[:2]


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction for Q(a, x) (modified Lentz)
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
    return min(1.0, math.exp(log_prefix) * h)


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    ALPHA = 0.05

    def __init__(self) -> None:
        self._results: Dict[str, List[Dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results: Optional[Dict[str, List[Dict]]]) -> None:
        self._results = {name: [dict(e) for e in winners] for name, winners in (results or {}).items()}

    # ------------------------------------------------------------ result view
    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = COLOR_BY_POSITION.get(position, "")
            reset = RESET if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners - draw terminated){reset}")
                continue
            for idx, emp in enumerate(winners, 1):
                print(
                    f"{color}  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {_department(emp['employee_id'])} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            print()

    # --------------------------------------------------------------- fairness
    def display_fairness_report(self, employees: List[Dict]) -> None:
        """Print the fairness report in English."""
        print(self._fairness_section(employees))

    def generate_report_content(self, employees: List[Dict]) -> str:
        """Return the full TXT report content."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now}",
            "",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append(f"=== {prize_name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  (no winners - draw terminated)")
            for idx, emp in enumerate(winners, 1):
                lines.append(
                    f"  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {_department(emp['employee_id'])} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
            lines.append("")
        lines.append(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[Dict]) -> str:
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_results(content)

    # ----------------------------------------------------------------- helpers
    def _unique_winners(self) -> List[Dict]:
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_section(self, employees: List[Dict]) -> str:
        lines = ["=== Fairness Report ==="]
        winners = self._unique_winners()
        if not employees or not winners:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)

        # Z-test: mean participation points of winners vs overall mean
        scores = [float(e["score"]) for e in employees]
        overall_mean = sum(scores) / len(scores)
        sigma = self._sample_std(scores)
        winner_scores = [float(e["score"]) for e in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        n = len(winner_scores)
        if sigma == 0:
            z = 0.0 if winner_mean == overall_mean else math.copysign(math.inf, winner_mean - overall_mean)
        else:
            z = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
        z_p = math.erfc(abs(z) / math.sqrt(2.0))

        lines.append("1) Participation points (Z-test)")
        lines.append(f"   Overall mean points: {overall_mean:.4f}")
        lines.append(f"   Winners mean points: {winner_mean:.4f} (n = {n})")
        lines.append(f"   Z = {self._fmt(z)}, p-value = {z_p:.4f}")
        lines.append(f"   Result: {self._verdict(z_p)}")

        # Chi-square: department winner ratios vs department proportions
        total = len(employees)
        dept_total = Counter(_department(e["employee_id"]) for e in employees)
        dept_win = Counter(_department(e["employee_id"]) for e in winners)
        total_winners = len(winners)
        chi2 = 0.0
        k = 0
        lines.append("2) Department winner ratios (Chi-square test)")
        lines.append("   Dept | Headcount share | Winner share | Winners | Expected")
        for dept in sorted(dept_total):
            share = dept_total[dept] / total
            expected = total_winners * share
            observed = dept_win.get(dept, 0)
            lines.append(
                f"   {dept:>4} | {share * 100:14.2f}% | {observed / total_winners * 100:11.2f}% | "
                f"{observed:7d} | {expected:8.2f}"
            )
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                k += 1
        df = k - 1
        chi_p = 1.0 if df < 1 else _gammaincc(df / 2.0, chi2 / 2.0)
        lines.append(f"   Chi-square = {chi2:.4f}, df = {max(df, 0)}, p-value = {chi_p:.4f}")
        lines.append(f"   Result: {self._verdict(chi_p)}")

        overall_ok = z_p > self.ALPHA and chi_p > self.ALPHA
        lines.append(
            "Overall: "
            + ("Statistically consistent with randomness" if overall_ok
               else "Statistically inconsistent with randomness (p <= 0.05 detected)")
        )
        return "\n".join(lines)

    @staticmethod
    def _sample_std(values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
        return math.sqrt(variance)

    @classmethod
    def _verdict(cls, p_value: float) -> str:
        if p_value > cls.ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness"

    @staticmethod
    def _fmt(value: float) -> str:
        if math.isinf(value):
            return "inf"
        return f"{value:.4f}"
