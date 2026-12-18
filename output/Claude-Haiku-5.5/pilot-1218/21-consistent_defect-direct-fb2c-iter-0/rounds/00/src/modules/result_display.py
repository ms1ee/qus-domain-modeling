"""Result presentation, fairness verification and report generation."""

import datetime
import math
from collections import Counter
from statistics import mean, pstdev

from utils.file_utils import FileUtils, extract_department


ALPHA = 0.05


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))

    # Continued fraction (modified Lentz) for Q(a, x).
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


def _chi2_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    if statistic <= 0:
        return 1.0
    return _gammaincc(df / 2.0, statistic / 2.0)


def _verdict(p_value):
    if p_value > ALPHA:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    COLORS = {0: "\033[91m", 1: "\033[94m", 2: "\033[92m"}  # red, blue, green
    RESET = "\033[0m"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store the draw results (dict prize name -> list of employees)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.COLORS.get(index, "")
            reset = self.RESET if color else ""
            print(f"{color}=== {prize_name}（{len(winners)} 人）==={reset}")
            if not winners:
                print(f"{color}  （无中奖者）{reset}")
            for i, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {i}. {winner['name']} | 工号：{winner['employee_id']} | "
                    f"部门：{extract_department(winner['employee_id'])} | "
                    f"积分：{winner['score']} | 在职月数：{winner['tenure']}{reset}"
                )
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._build_fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        now = datetime.datetime.now()
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULTS",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results.")
        for index, (prize_name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"[{index}] {prize_name} ({len(winners)} winner(s))")
            for i, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {extract_department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            lines.append("")
        lines.extend(self._build_fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as a TXT file; return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_report_path()
        return self._file_utils.save_text_file(path, content)

    # ------------------------------------------------------------------
    # Fairness computation
    # ------------------------------------------------------------------
    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _build_fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        winners = self._unique_winners()
        if not employees or not winners:
            lines.append("No winners available for fairness evaluation.")
            return lines

        # 1) Z-test on participation points.
        all_scores = [e["score"] for e in employees]
        overall_mean = mean(all_scores)
        overall_sd = pstdev(all_scores)
        winner_scores = [w["score"] for w in winners]
        n = len(winner_scores)
        winners_mean = mean(winner_scores)

        lines.append("")
        lines.append("1) Participation points: Z-test (winners vs. overall mean)")
        lines.append(f"   Overall mean: {overall_mean:.4f}")
        lines.append(f"   Winners mean: {winners_mean:.4f} (n = {n})")
        if overall_sd == 0:
            lines.append("   Z-test not computable: zero variance in participation points.")
        else:
            z_value = (winners_mean - overall_mean) / (overall_sd / math.sqrt(n))
            p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
            lines.append(f"   Z = {z_value:.4f}, p-value = {p_value:.4f}")
            lines.append(f"   Result: {_verdict(p_value)}")

        # 2) Chi-square test on department winner ratios.
        population_counts = Counter(extract_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(extract_department(w["employee_id"]) for w in winners)
        total_population = len(employees)
        total_winners = len(winners)

        lines.append("")
        lines.append("2) Department winner ratios: Chi-square test")
        for dept in sorted(population_counts):
            pop = population_counts[dept]
            won = winner_counts.get(dept, 0)
            lines.append(
                f"   Dept {dept}: population {pop} ({pop / total_population * 100:.2f}%), "
                f"winners {won} ({won / total_winners * 100:.2f}%)"
            )

        dept_count = len(population_counts)
        if dept_count < 2:
            lines.append("   Chi-square test not computable: fewer than 2 departments.")
        else:
            chi2 = 0.0
            for dept, pop in population_counts.items():
                expected = total_winners * pop / total_population
                observed = winner_counts.get(dept, 0)
                chi2 += (observed - expected) ** 2 / expected
            df = dept_count - 1
            p_value = _chi2_sf(chi2, df)
            lines.append(f"   Chi-square = {chi2:.4f}, df = {df}, p-value = {p_value:.4f}")
            lines.append(f"   Result: {_verdict(p_value)}")

        return lines
