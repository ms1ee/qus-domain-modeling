"""Draw result presentation, fairness analysis (Z-test, chi-squared test, randomness marking) and report export."""

import math
import statistics
from datetime import datetime

from utils.file_utils import FileUtils
from utils.helpers import get_department


class ResultDisplay:
    ANSI_RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green; others use default color.
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ---------------------------------------------------------- result viewing
    def display_results(self, use_color=True):
        print(self._render_results(use_color))

    def _render_results(self, use_color):
        if not self.results:
            return "No draw results available."
        header = f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS[index] if use_color and index < len(self.PRIZE_COLORS) else ""
            reset = self.ANSI_RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners: draw terminated or insufficient candidates){reset}")
            else:
                lines.append(f"{color}{header}{reset}")
                for i, emp in enumerate(winners, start=1):
                    row = (
                        f"{i:<5}{emp['name']:<12}{emp['employee_id']:<14}"
                        f"{get_department(emp['employee_id']):<6}{emp['score']:<8}{emp['tenure']:<10}"
                    )
                    lines.append(f"{color}{row}{reset}")
            lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------- statistics
    @staticmethod
    def _regularized_gamma_q(a, x):
        """Regularized upper incomplete gamma function Q(a, x)."""
        if x <= 0:
            return 1.0
        log_prefactor = -x + a * math.log(x) - math.lgamma(a)
        if x < a + 1.0:
            # Series expansion for P(a, x); Q = 1 - P
            ap = a
            term = 1.0 / a
            total = term
            for _ in range(500):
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
        for i in range(1, 500):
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

    @classmethod
    def _chi2_p_value(cls, chi2_stat, df):
        if df <= 0:
            return 1.0
        return cls._regularized_gamma_q(df / 2.0, chi2_stat / 2.0)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def evaluate_fairness(self, employees):
        """
        Compute fairness statistics.
        - Z-test: mean participation points of unique winners vs overall mean (known population std).
        - Chi-squared goodness-of-fit: observed winners per department vs expected (n * department share).
        - Randomness marking: PASS when neither test rejects randomness at alpha = 0.05.
        """
        total = len(employees)
        winners = self._unique_winners()
        n = len(winners)
        result = {
            "total": total,
            "winners": n,
            "pop_mean": None,
            "pop_std": None,
            "win_mean": None,
            "z_stat": None,
            "z_p_value": None,
            "chi2_stat": None,
            "chi2_df": None,
            "chi2_p_value": None,
            "departments": [],
            "randomness_passed": None,
        }
        if total == 0 or n == 0:
            return result

        all_scores = [emp["score"] for emp in employees]
        pop_mean = sum(all_scores) / total
        pop_std = statistics.pstdev(all_scores)
        win_mean = sum(w["score"] for w in winners) / n
        result["pop_mean"] = pop_mean
        result["pop_std"] = pop_std
        result["win_mean"] = win_mean

        if pop_std == 0:
            z_p = 1.0 if win_mean == pop_mean else 0.0
        else:
            z_stat = (win_mean - pop_mean) / (pop_std / math.sqrt(n))
            z_p = math.erfc(abs(z_stat) / math.sqrt(2))  # two-sided
            result["z_stat"] = z_stat
        result["z_p_value"] = z_p

        dept_pop = {}
        for emp in employees:
            dept = get_department(emp["employee_id"])
            dept_pop[dept] = dept_pop.get(dept, 0) + 1
        dept_win = {}
        for emp in winners:
            dept = get_department(emp["employee_id"])
            dept_win[dept] = dept_win.get(dept, 0) + 1

        chi2_stat = 0.0
        departments = []
        for dept in sorted(dept_pop):
            count = dept_pop[dept]
            share = count / total
            expected = n * share
            observed = dept_win.get(dept, 0)
            chi2_stat += (observed - expected) ** 2 / expected
            departments.append({
                "dept": dept,
                "headcount": count,
                "share": share,
                "winners": observed,
                "win_share": observed / n,
            })
        df = len(dept_pop) - 1
        chi2_p = self._chi2_p_value(chi2_stat, df)
        result["departments"] = departments
        result["chi2_stat"] = chi2_stat
        result["chi2_df"] = df
        result["chi2_p_value"] = chi2_p

        alpha = self.SIGNIFICANCE_LEVEL
        result["randomness_passed"] = (z_p >= alpha) and (chi2_p >= alpha)
        return result

    def evaluate_randomness(self, employees):
        """Automatic randomness marking: returns a dict with 'verdict' ('PASS'/'FAIL'/'N/A') and p-values."""
        stats = self.evaluate_fairness(employees)
        if stats["randomness_passed"] is None:
            verdict = "N/A"
        else:
            verdict = "PASS" if stats["randomness_passed"] else "FAIL"
        return {
            "verdict": verdict,
            "z_p_value": stats["z_p_value"],
            "chi2_p_value": stats["chi2_p_value"],
        }

    # ------------------------------------------------------------- fairness
    def _fairness_section(self, employees):
        lines = ["=== Fairness Report ==="]
        if len(employees) == 0:
            lines.append("No employee data available.")
            return "\n".join(lines)
        stats = self.evaluate_fairness(employees)
        lines.append(f"Total employees: {stats['total']}")
        lines.append(f"Unique winners: {stats['winners']}")
        if stats["winners"] == 0:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)
        alpha = self.SIGNIFICANCE_LEVEL

        lines.append("")
        lines.append("[1] Participation points: winners vs overall (Z-test)")
        lines.append(f"  Overall mean points: {stats['pop_mean']:.4f}")
        lines.append(f"  Winners mean points: {stats['win_mean']:.4f}")
        lines.append(f"  Overall std deviation (population): {stats['pop_std']:.4f}")
        if stats["z_stat"] is None:
            lines.append("  Z statistic: N/A (zero variance in participation points)")
        else:
            lines.append(f"  Z statistic: {stats['z_stat']:.4f}")
        lines.append(f"  p-value (two-sided): {stats['z_p_value']:.4f}")
        if stats["z_p_value"] < alpha:
            lines.append("  Conclusion: significant difference at alpha=0.05 (possible bias)")
        else:
            lines.append("  Conclusion: no significant difference at alpha=0.05")

        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion (Chi-squared goodness-of-fit)")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Win share':>12}{'Diff':>10}"
        )
        for d in stats["departments"]:
            diff = d["win_share"] - d["share"]
            lines.append(
                f"  {d['dept']:<6}{d['headcount']:>10}{d['share'] * 100:>9.2f}%{d['winners']:>10}"
                f"{d['win_share'] * 100:>11.2f}%{diff * 100:>+9.2f}%"
            )
        lines.append(f"  Chi-squared statistic: {stats['chi2_stat']:.4f}")
        lines.append(f"  Degrees of freedom: {stats['chi2_df']}")
        lines.append(f"  p-value: {stats['chi2_p_value']:.4f}")
        if stats["chi2_p_value"] < alpha:
            lines.append("  Conclusion: department winner ratios deviate significantly from proportions")
        else:
            lines.append("  Conclusion: department winner ratios consistent with proportions")

        lines.append("")
        verdict = "PASS" if stats["randomness_passed"] else "FAIL"
        lines.append("[3] Randomness automatic marking")
        lines.append(f"  Result: {verdict}")
        lines.append(
            f"  Z-test p-value: {stats['z_p_value']:.4f}, chi-squared p-value: {stats['chi2_p_value']:.4f}, "
            f"threshold alpha=0.05"
        )
        return "\n".join(lines)

    def display_fairness_report(self, employees):
        print(self._fairness_section(employees))

    # ------------------------------------------------------------ export
    def _header(self):
        return "\n".join([
            "==========================================",
            " Cheng Qingdao District 1 Lottery Report",
            f" Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "==========================================",
            "",
        ])

    def generate_report_content(self, employees):
        body = [
            self._render_results(use_color=False),
            self._fairness_section(employees),
        ]
        return self._header() + "\n" + "\n".join(body) + "\n"

    def save_report(self, employees):
        """Save draw results and the fairness report as two TXT files. Returns the fairness report path."""
        results_path = self._file_utils.unique_path(
            self._file_utils.build_timestamped_path("lottery_result")
        )
        report_path = self._file_utils.unique_path(
            self._file_utils.build_timestamped_path("fairness_report")
        )
        results_content = self._header() + "\n" + self._render_results(use_color=False) + "\n"
        report_content = self._header() + "\n" + self._fairness_section(employees) + "\n"
        self._file_utils.write_text(results_path, results_content)
        return self._file_utils.write_text(report_path, report_content)
