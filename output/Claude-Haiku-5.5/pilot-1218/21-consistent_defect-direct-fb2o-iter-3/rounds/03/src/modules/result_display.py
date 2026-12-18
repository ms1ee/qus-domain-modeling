"""Result presentation, fairness verification (Z-test, Chi-square) and report saving."""

import math
import os
from datetime import datetime

from utils.file_utils import FileUtils, get_department

RESET = "\033[0m"
PRIZE_COLORS = {
    "First Prize": "\033[31m",
    "Second Prize": "\033[34m",
    "Third Prize": "\033[32m",
}
ALPHA = 0.05


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def _gamma_series(a: float, x: float) -> float:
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


def chi_square_sf(chi2: float, dof: int) -> float:
    """Survival function P(X > chi2) for chi-square distribution with dof degrees of freedom."""
    if dof <= 0:
        return 1.0
    return _gammaincc(dof / 2.0, chi2 / 2.0)


def normal_two_tailed_p(z: float) -> float:
    """Two-tailed p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        self._results = dict(results) if results else {}

    # ------------------------------------------------------------------ results

    def display_results(self) -> None:
        """Print winners grouped by prize with prize-specific colors."""
        if not self._results:
            print("尚无抽奖结果。")
            return
        print("\n===== 抽奖结果 =====")
        for prize_name, winners in self._results.items():
            color = PRIZE_COLORS.get(prize_name, "")
            reset = RESET if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} 人) ==={reset}")
            if not winners:
                print(f"{color}  (无中奖者){reset}")
            for i, e in enumerate(winners, 1):
                print(
                    f"{color}  {i}. {e['name']} | 工号 {e['employee_id']} | "
                    f"部门 {get_department(e['employee_id'])} | "
                    f"积分 {e['score']} | 入职月数 {e['tenure']}{reset}"
                )

    # ----------------------------------------------------------------- fairness

    def _all_win_records(self) -> list:
        records = []
        for winners in self._results.values():
            records.extend(winners)
        return records

    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for e in self._all_win_records():
            if e["employee_id"] not in seen:
                seen.add(e["employee_id"])
                unique.append(e)
        return unique

    def _fairness_lines(self, employees) -> list:
        lines = ["===== Fairness Report ====="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        unique_winners = self._unique_winners()
        win_records = self._all_win_records()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Unique winners: {len(unique_winners)}")
        lines.append(f"Total win records: {len(win_records)}")

        if not unique_winners:
            lines.append("No winners to analyze.")
            return lines

        # Z-test on participation points: winners' mean vs. overall mean.
        scores_all = [float(e["score"]) for e in employees]
        n_all = len(scores_all)
        mu = sum(scores_all) / n_all
        sigma = math.sqrt(sum((x - mu) ** 2 for x in scores_all) / n_all)
        winner_scores = [float(e["score"]) for e in unique_winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        n_w = len(winner_scores)

        lines.append("")
        lines.append("--- Z-test: participation points of winners vs. overall mean ---")
        lines.append(f"Overall mean points: {mu:.4f}")
        lines.append(f"Winners mean points: {winner_mean:.4f}")
        if sigma == 0 or n_w == 0:
            z = 0.0
            p_z = 1.0
            lines.append("Standard deviation is zero; Z-test not applicable.")
        else:
            z = (winner_mean - mu) / (sigma / math.sqrt(n_w))
            p_z = normal_two_tailed_p(z)
        lines.append(f"Z = {z:.4f}, p-value = {p_z:.4f}")
        lines.append(self._verdict(p_z))

        # Chi-square on department distribution of winners vs. department proportions.
        dept_counts = {}
        for e in employees:
            d = get_department(e["employee_id"])
            dept_counts[d] = dept_counts.get(d, 0) + 1
        dept_wins = {}
        for e in win_records:
            d = get_department(e["employee_id"])
            dept_wins[d] = dept_wins.get(d, 0) + 1

        total_wins = len(win_records)
        chi2 = 0.0
        effective_depts = 0
        lines.append("")
        lines.append("--- Chi-square: department winner ratio vs. department proportion ---")
        lines.append(f"{'Dept':<6}{'Headcount%':>12}{'Winners':>10}{'Winner%':>10}")
        for d in sorted(dept_counts):
            share = dept_counts[d] / n_all
            obs = dept_wins.get(d, 0)
            exp = total_wins * share
            if total_wins > 0:
                win_share = obs / total_wins
            else:
                win_share = 0.0
            lines.append(
                f"{d:<6}{share * 100:>11.2f}%{obs:>10}{win_share * 100:>9.2f}%"
            )
            if exp > 0:
                chi2 += (obs - exp) ** 2 / exp
                effective_depts += 1

        dof = effective_depts - 1
        p_chi = chi_square_sf(chi2, dof) if dof > 0 else 1.0
        lines.append(f"Chi-square = {chi2:.4f}, df = {max(dof, 0)}, p-value = {p_chi:.4f}")
        lines.append(self._verdict(p_chi))

        lines.append("")
        overall_ok = p_z > ALPHA and p_chi > ALPHA
        if overall_ok:
            lines.append("Overall: Statistically consistent with randomness")
        else:
            lines.append("Overall: Not statistically consistent with randomness (p <= 0.05 in at least one test)")
        return lines

    @staticmethod
    def _verdict(p: float) -> str:
        if p > ALPHA:
            return "Result: Statistically consistent with randomness"
        return "Result: Statistically inconsistent with randomness (p <= 0.05)"

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        if not self._results:
            print("尚无抽奖结果，无法生成公平性报告。")
            return
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------- file output

    def _results_lines(self) -> list:
        lines = ["===== Lottery Results ====="]
        if not self._results:
            lines.append("No draw results.")
            return lines
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} ({len(winners)}) ---")
            if not winners:
                lines.append("  (no winners)")
            for i, e in enumerate(winners, 1):
                lines.append(
                    f"  {i}. {e['name']} | ID {e['employee_id']} | "
                    f"Dept {get_department(e['employee_id'])} | "
                    f"Points {e['score']} | Tenure {e['tenure']} months"
                )
        return lines

    def generate_report_content(self, employees) -> str:
        """Return the full text of the TXT report (results + fairness report)."""
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        body = self._results_lines() + [""] + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees) -> str:
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt under ./output. Returns the path."""
        content = self.generate_report_content(employees)
        filename = FileUtils.timestamp_filename()
        path = os.path.join(os.getcwd(), "output", filename)
        return self._file_utils.write_text(path, content)
