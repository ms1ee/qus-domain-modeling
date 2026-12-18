"""Result presentation, fairness verification and report generation."""

import math
import os
from datetime import datetime
from statistics import mean, pstdev

from utils.file_utils import FileUtils


def _gammaincc_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for P(a, x), then Q = 1 - P
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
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
    return max(0.0, min(1.0, math.exp(log_prefactor) * h))


def _chi2_sf(chi2, df):
    """Survival function (p-value) of the chi-squared distribution."""
    return _gammaincc_upper(df / 2.0, chi2 / 2.0)


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    ANSI_RESET = "\033[0m"
    PRIZE_COLORS = {
        0: "\033[31m",  # First Prize: red
        1: "\033[34m",  # Second Prize: blue
        2: "\033[32m",  # Third Prize: green
    }
    ALPHA = 0.05
    RESULT_PREFIX = "lottery_result"

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------------
    # Results view
    # ------------------------------------------------------------------
    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self.results:
            print("暂无抽奖结果。")
            return
        print("\n===== 抽奖结果 =====")
        for rank, (name, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS.get(rank, "")
            reset = self.ANSI_RESET if color else ""
            print(f"{color}[{name}] 共 {len(winners)} 人{reset}")
            if not winners:
                print(f"{color}  （无中奖者）{reset}")
                continue
            print(f"{color}  {'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<10}{reset}")
            for idx, emp in enumerate(winners, start=1):
                print(
                    f"{color}  {idx:<6}{emp['name']:<12}{emp['employee_id']:<12}"
                    f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}{reset}"
                )

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _unique_winners(self):
        seen = {}
        for winners in self.results.values():
            for emp in winners:
                seen.setdefault(emp["employee_id"], emp)
        return list(seen.values())

    def _compute_z_test(self, employees):
        winners = self._unique_winners()
        population = [emp["score"] for emp in employees]
        pop_mean = mean(population) if population else 0.0
        pop_std = pstdev(population) if len(population) > 1 else 0.0
        n = len(winners)

        stats = {
            "population_mean": pop_mean,
            "population_std": pop_std,
            "winner_count": n,
            "winner_mean": None,
            "z": None,
            "p": None,
            "note": "",
        }

        if n == 0:
            stats["note"] = "No winners; Z-test is not applicable."
        else:
            winner_mean = mean([emp["score"] for emp in winners])
            stats["winner_mean"] = winner_mean
            if pop_std == 0:
                stats["note"] = "Z-test is not applicable: zero variance in participation points."
            else:
                z = (winner_mean - pop_mean) / (pop_std / math.sqrt(n))
                stats["z"] = z
                stats["p"] = math.erfc(abs(z) / math.sqrt(2))  # two-sided p-value
        return stats

    def _compute_chi_square(self, employees):
        """Chi-squared goodness-of-fit: winner counts per department vs. headcount proportions."""
        winners = self._unique_winners()
        total = len(employees)
        n = len(winners)

        headcount = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            headcount[dept] = headcount.get(dept, 0) + 1
        win_count = {}
        for emp in winners:
            dept = emp["employee_id"][:2]
            win_count[dept] = win_count.get(dept, 0) + 1

        stats = {
            "chi2": None,
            "df": None,
            "p": None,
            "note": "",
        }

        depts = sorted(headcount)
        if n == 0 or total == 0:
            stats["note"] = "No winners; chi-squared test is not applicable."
            return stats
        if len(depts) < 2:
            stats["note"] = "Only one department; chi-squared test is not applicable."
            return stats

        chi2 = 0.0
        small_expected = False
        for dept in depts:
            expected = n * headcount[dept] / total
            observed = win_count.get(dept, 0)
            if expected < 5:
                small_expected = True
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected

        df = len(depts) - 1
        stats["chi2"] = chi2
        stats["df"] = df
        stats["p"] = _chi2_sf(chi2, df)
        if small_expected:
            stats["note"] = "Warning: some expected counts are below 5; results are approximate."
        return stats

    def _randomness_verdict(self, z_stats, chi_stats):
        """Automatic randomness marking: PASS if no applicable test rejects at alpha."""
        p_values = [s["p"] for s in (z_stats, chi_stats) if s["p"] is not None]
        if not p_values:
            return "INCONCLUSIVE"
        if all(p >= self.ALPHA for p in p_values):
            return "PASS"
        return "FAIL"

    def _department_rows(self, employees):
        total = len(employees)
        winners = self._unique_winners()
        n = len(winners)

        headcount = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            headcount[dept] = headcount.get(dept, 0) + 1
        win_count = {}
        for emp in winners:
            dept = emp["employee_id"][:2]
            win_count[dept] = win_count.get(dept, 0) + 1

        rows = []
        for dept in sorted(headcount):
            pop_ratio = headcount[dept] / total if total else 0.0
            wc = win_count.get(dept, 0)
            win_ratio = wc / n if n else 0.0
            rows.append((dept, headcount[dept], pop_ratio, wc, win_ratio, win_ratio - pop_ratio))
        return rows

    def _fairness_section(self, employees):
        lines = []
        z_stats = self._compute_z_test(employees)
        chi_stats = self._compute_chi_square(employees)
        verdict = self._randomness_verdict(z_stats, chi_stats)

        lines.append("===== Fairness Report =====")
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Overall mean participation points: {z_stats['population_mean']:.4f}")
        lines.append(f"Overall std. deviation (population): {z_stats['population_std']:.4f}")
        lines.append(f"Unique winners: {z_stats['winner_count']}")
        lines.append("")

        lines.append("Z-test: mean participation points of winners vs. overall mean")
        if z_stats["winner_mean"] is None:
            lines.append(f"  {z_stats['note']}")
        else:
            lines.append(f"  Winner mean: {z_stats['winner_mean']:.4f}")
            if z_stats["z"] is None:
                lines.append(f"  {z_stats['note']}")
            else:
                lines.append(f"  Z = {z_stats['z']:.4f}")
                lines.append(f"  p-value (two-sided) = {z_stats['p']:.4f}")
                if z_stats["p"] < self.ALPHA:
                    lines.append(f"  Conclusion: significant difference at alpha={self.ALPHA}")
                else:
                    lines.append(f"  Conclusion: no significant difference at alpha={self.ALPHA}")
        lines.append("")

        lines.append("Chi-squared test: department winner distribution vs. department proportions")
        if chi_stats["chi2"] is None:
            lines.append(f"  {chi_stats['note']}")
        else:
            lines.append(f"  Chi-squared = {chi_stats['chi2']:.4f}")
            lines.append(f"  Degrees of freedom = {chi_stats['df']}")
            lines.append(f"  p-value = {chi_stats['p']:.4f}")
            if chi_stats["p"] < self.ALPHA:
                lines.append(f"  Conclusion: winner distribution deviates significantly at alpha={self.ALPHA}")
            else:
                lines.append(f"  Conclusion: no significant deviation at alpha={self.ALPHA}")
            if chi_stats["note"]:
                lines.append(f"  {chi_stats['note']}")
        lines.append("")

        lines.append(f"Randomness Automatic Marking: {verdict}")
        lines.append("")

        lines.append("Department analysis: winner ratio vs. department headcount ratio")
        header = f"  {'Dept':<8}{'Headcount':>10}{'Headcount%':>12}{'Winners':>10}{'Winner%':>10}{'Diff':>10}"
        lines.append(header)
        for dept, count, pop_ratio, wc, win_ratio, diff in self._department_rows(employees):
            lines.append(
                f"  {dept:<8}{count:>10}{pop_ratio:>12.2%}{wc:>10}{win_ratio:>10.2%}{diff:>+10.2%}"
            )
        return "\n".join(lines)

    def _results_section(self):
        lines = ["===== Draw Results ====="]
        if not self.results:
            lines.append("No draw results.")
            return "\n".join(lines)
        for name, winners in self.results.items():
            lines.append(f"[{name}] {len(winners)} winner(s)")
            for idx, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        print()
        print(self._fairness_section(employees))
        print()

    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        return "\n".join(
            header
            + [self._results_section(), "", self._fairness_section(employees), ""]
        )

    def _unique_result_path(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        directory = self.file_utils.output_dir
        path = os.path.join(directory, f"{self.RESULT_PREFIX}_{stamp}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{self.RESULT_PREFIX}_{stamp}_{counter}.txt")
            counter += 1
        return path

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._unique_result_path()
        return self.file_utils.write_text_file(path, content)
