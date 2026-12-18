"""Result presentation, fairness testing and report generation."""

import datetime
import statistics as pystats
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, two_sided_t_pvalue

ALPHA = 0.05


class ResultDisplay:
    """Displays lottery results and produces the fairness report."""

    # Terminal colors: First Prize red, Second Prize blue, Third Prize green, others default
    COLOR_CODES = ["\033[91m", "\033[94m", "\033[92m"]
    RESET = "\033[0m"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ #
    # Results view
    # ------------------------------------------------------------------ #
    def display_results(self):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        for idx, (prize_name, winners) in enumerate(self._results.items()):
            color = self.COLOR_CODES[idx] if idx < len(self.COLOR_CODES) else ""
            reset = self.RESET if color else ""
            print(f"{color}=== {prize_name} (共 {len(winners)} 人) ==={reset}")
            if not winners:
                print(f"{color}  (无中奖者){reset}")
            for i, w in enumerate(winners, 1):
                print(f"{color}{self._format_winner(w, i)}{reset}")
            print()

    @staticmethod
    def _format_winner(w, index):
        return (f"{index:>3}. 姓名: {w['name']} | 员工编号: {w['employee_id']} | "
                f"部门: {w['employee_id'][:2]} | 参与积分: {w['score']} | "
                f"工龄(月): {w['tenure']}")

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _unique_winners(self):
        seen = set()
        winners = []
        for group in self._results.values():
            for w in group:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    winners.append(w)
        return winners

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        if not winners or not employees:
            return None

        # Test 1: one-sample t-test on participation points (winners vs overall mean)
        pop_scores = [e["score"] for e in employees]
        pop_mean = pystats.mean(pop_scores)
        n = len(winners)
        win_scores = [w["score"] for w in winners]
        win_mean = pystats.mean(win_scores)
        t_result = None
        if n >= 2:
            sd = pystats.stdev(win_scores)
            if sd == 0:
                if win_mean == pop_mean:
                    t_stat, p_val = 0.0, 1.0
                else:
                    t_stat, p_val = float("inf"), 0.0
            else:
                t_stat = (win_mean - pop_mean) / (sd / n ** 0.5)
                p_val = two_sided_t_pvalue(t_stat, n - 1)
            t_result = {"t": t_stat, "df": n - 1, "p": p_val}

        # Test 2: chi-square goodness of fit on department winner counts
        total_pop = len(employees)
        dept_pop = Counter(e["employee_id"][:2] for e in employees)
        dept_win = Counter(w["employee_id"][:2] for w in winners)
        rows = []
        chi2 = 0.0
        k = 0
        for dept in sorted(dept_pop):
            share = dept_pop[dept] / total_pop
            expected = n * share
            observed = dept_win.get(dept, 0)
            rows.append((dept, share, observed / n, observed))
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                k += 1
        chi_result = None
        df = k - 1
        if df >= 1:
            chi_result = {"chi2": chi2, "df": df, "p": chi_square_sf(chi2, df)}

        return {
            "winners": n,
            "pop_mean": pop_mean,
            "win_mean": win_mean,
            "t_test": t_result,
            "dept_rows": rows,
            "chi_test": chi_result,
        }

    def _build_fairness_lines(self, employees):
        info = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        if info is None:
            lines.append("No winners to evaluate.")
            return lines

        lines.append(f"Unique winners evaluated: {info['winners']}")
        lines.append("")
        lines.append("[1] Participation points: winners vs overall mean (one-sample t-test)")
        lines.append(f"    Overall mean points : {info['pop_mean']:.2f}")
        lines.append(f"    Winners mean points : {info['win_mean']:.2f}")
        t_res = info["t_test"]
        if t_res is None:
            lines.append("    Not enough winners for a t-test (need at least 2).")
            p_t = None
        else:
            p_t = t_res["p"]
            lines.append(f"    t = {t_res['t']:.4f}, df = {t_res['df']}, p-value = {p_t:.4f}")
            if p_t < ALPHA:
                lines.append("    Result: significant difference from overall mean (p < 0.05)")
            else:
                lines.append("    Result: no significant difference from overall mean (p >= 0.05)")

        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion (chi-square test)")
        lines.append("    Dept | Population share | Winner share | Winners")
        for dept, share, w_share, cnt in info["dept_rows"]:
            lines.append(f"    {dept:>4} | {share * 100:>14.2f}% | {w_share * 100:>10.2f}% | {cnt:>7}")
        chi_res = info["chi_test"]
        if chi_res is None:
            lines.append("    Not enough departments for a chi-square test.")
            p_c = None
        else:
            p_c = chi_res["p"]
            lines.append(f"    chi2 = {chi_res['chi2']:.4f}, df = {chi_res['df']}, p-value = {p_c:.4f}")
            if p_c < ALPHA:
                lines.append("    Result: department ratios deviate significantly (p < 0.05)")
            else:
                lines.append("    Result: department ratios consistent with proportions (p >= 0.05)")

        lines.append("")
        p_values = [p for p in (p_t, p_c) if p is not None]
        if all(p >= ALPHA for p in p_values):
            lines.append("Verdict: REASONABLE - results are consistent with random selection.")
        else:
            lines.append("Verdict: REVIEW RECOMMENDED - statistically significant deviation detected.")
        lines.append("Note: points- or tenure-based weighting intentionally favors certain "
                     "employees, so deviations under those rules are expected by design.")
        return lines

    # ------------------------------------------------------------------ #
    # Output
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        """Print the fairness report to the terminal."""
        print("\n".join(self._build_fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} (count: {len(winners)}) ---")
            if not winners:
                lines.append("  (no winners)")
            for i, w in enumerate(winners, 1):
                lines.append(self._format_winner(w, i))
            lines.append("")
        lines.extend(self._build_fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content, "lottery_report")
