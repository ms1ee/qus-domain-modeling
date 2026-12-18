"""Result presentation, fairness verification and report generation."""

import datetime
import math
import os
import statistics
from collections import Counter

from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# Colors by prize position: First Prize red, Second Prize blue, Third Prize green, others default.
PRIZE_COLOR_CODES = ("31", "34", "32")
SIGNIFICANCE_LEVEL = 0.05
REPORT_DIRECTORY = "output"
# Saved files are named LotteryResults_YYYYMMDD_HHMMSS.txt
REPORT_PREFIX = "LotteryResults"

if os.name == "nt":
    # Enable ANSI escape processing in Windows terminals.
    os.system("")


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    eps = 3e-14
    fpmin = 1e-300
    gln = math.lgamma(a)
    if x < a + 1.0:
        # Series representation for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x).
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return max(0.0, min(1.0, math.exp(-x + a * math.log(x) - gln) * h))


def chi_square_p_value(statistic, degrees_of_freedom):
    """Right-tail p-value of the chi-squared distribution."""
    return _regularized_gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: dict prize name -> list of winner dicts, in prize order."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ results view
    def display_results(self):
        if not self._results:
            print("暂无抽奖结果。")
            return
        use_color = self._use_color()
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLOR_CODES[index] if index < len(PRIZE_COLOR_CODES) else None
            header = f"=== {name}（{len(winners)} 人）==="
            print(self._colorize(header, color, use_color))
            if not winners:
                print("  （无中奖者）")
            for position, winner in enumerate(winners, start=1):
                line = (
                    f"{position:>4}. {winner['name']} | 工号: {winner['employee_id']} | "
                    f"部门: {self._department(winner['employee_id'])} | "
                    f"积分: {winner['score']} | 在职: {winner['tenure']} 个月"
                )
                print(self._colorize(line, color, use_color))
            print()

    # ------------------------------------------------------------------ fairness
    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            f"Total participants: {len(employees)}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for name, winners in self._results.items():
            lines.append(f"[{name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(REPORT_DIRECTORY, REPORT_PREFIX, ".txt")
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------------ internals
    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        if not self._results:
            lines.append("No draw results available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        total = len(employees)
        all_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(w["score"]) for w in winners]
        overall_mean = sum(all_scores) / total
        winner_count = len(winners)
        winner_mean = sum(winner_scores) / winner_count

        lines.append(f"Total participants: {total}")
        lines.append(f"Total unique winners: {winner_count}")
        lines.append(f"Overall mean participation points: {overall_mean:.4f}")
        lines.append(f"Winners' mean participation points: {winner_mean:.4f}")
        lines.append("")
        lines.append("-- Z-test: winners' mean points vs. overall mean --")

        sigma = statistics.pstdev(all_scores)
        if sigma == 0:
            lines.append("Z-test not applicable: population standard deviation is zero.")
        else:
            z_stat = (winner_mean - overall_mean) / (sigma / math.sqrt(winner_count))
            p_value = math.erfc(abs(z_stat) / math.sqrt(2.0))
            lines.append(f"Z statistic: {z_stat:.4f}")
            lines.append(f"p-value (two-tailed): {p_value:.4f}")
            if p_value < SIGNIFICANCE_LEVEL:
                lines.append(
                    f"Conclusion: significant difference at alpha={SIGNIFICANCE_LEVEL} "
                    "(winners' points differ from the overall mean)."
                )
            else:
                lines.append(
                    f"Conclusion: no significant difference at alpha={SIGNIFICANCE_LEVEL} "
                    "(winners' points are consistent with the overall mean)."
                )

        lines.append("")
        lines.append("-- Department analysis (first 2 digits of employee ID) --")
        lines.append(
            f"{'Dept':<8}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Win share':>12}"
        )
        headcount = Counter(self._department(e["employee_id"]) for e in employees)
        win_counts = Counter(self._department(w["employee_id"]) for w in winners)
        depts = sorted(headcount)
        for dept in depts:
            share = headcount[dept] / total
            won = win_counts.get(dept, 0)
            win_share = won / winner_count
            lines.append(
                f"{dept:<8}{headcount[dept]:>10}{share * 100:>9.2f}%"
                f"{won:>10}{win_share * 100:>11.2f}%"
            )

        lines.append("")
        lines.append(
            "-- Chi-squared goodness-of-fit: winner distribution vs. department proportions --"
        )
        if len(depts) < 2:
            lines.append("Chi-squared test not applicable: fewer than two departments.")
        else:
            chi2 = 0.0
            small_expected = False
            for dept in depts:
                expected = winner_count * headcount[dept] / total
                observed = win_counts.get(dept, 0)
                if expected < 5:
                    small_expected = True
                chi2 += (observed - expected) ** 2 / expected
            df = len(depts) - 1
            p_chi = chi_square_p_value(chi2, df)
            lines.append(f"Chi-squared statistic: {chi2:.4f}")
            lines.append(f"Degrees of freedom: {df}")
            lines.append(f"p-value: {p_chi:.4f}")
            if small_expected:
                lines.append("Note: some expected counts are below 5; the approximation may be rough.")
            if p_chi < SIGNIFICANCE_LEVEL:
                lines.append(
                    f"Conclusion: winner distribution differs significantly from department "
                    f"proportions at alpha={SIGNIFICANCE_LEVEL}."
                )
            else:
                lines.append(
                    f"Conclusion: no significant difference between winner distribution and "
                    f"department proportions at alpha={SIGNIFICANCE_LEVEL}."
                )
        lines.append("")
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    @staticmethod
    def _department(employee_id):
        return employee_id[:2]

    @staticmethod
    def _use_color():
        return "NO_COLOR" not in os.environ

    @staticmethod
    def _colorize(text, color_code, enabled):
        if not enabled or color_code is None:
            return text
        return f"\033[{color_code}m{text}{ANSI_RESET}"
