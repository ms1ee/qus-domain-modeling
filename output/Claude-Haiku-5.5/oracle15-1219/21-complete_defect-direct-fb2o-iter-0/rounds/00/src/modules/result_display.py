"""Result presentation, fairness verification and report saving."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports."""

    RESET = "\033[0m"
    # Colors by prize position: 1st red, 2nd blue, 3rd green, others default
    POSITION_COLORS = ["\033[31m", "\033[34m", "\033[32m"]

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------ results view
    def display_results(self):
        """Print winners grouped by prize with colors by prize position."""
        if not self.results:
            print("暂无抽奖结果。")
            return
        header = f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<8}"
        for idx, (prize, winners) in enumerate(self.results.items()):
            color = self.POSITION_COLORS[idx] if idx < len(self.POSITION_COLORS) else ""
            reset = self.RESET if color else ""
            print(f"{color}=== {prize}（{len(winners)} 人）==={reset}")
            if not winners:
                print(f"{color}  本奖项未抽出中奖者。{reset}")
                continue
            print(f"{color}{header}{reset}")
            for i, e in enumerate(winners, 1):
                row = (
                    f"{i:<6}{e['name']:<12}{e['employee_id']:<12}"
                    f"{e['employee_id'][:2]:<6}{e['score']:<8}{e['tenure']:<8}"
                )
                print(f"{color}{row}{reset}")
            print()

    def generate_results_content(self):
        """Plain-text version of draw results for TXT output."""
        lines = [f"Draw results - {datetime.now():%Y-%m-%d %H:%M:%S}", "=" * 60]
        if not self.results:
            lines.append("No draw results.")
        for prize, winners in self.results.items():
            lines.append(f"[{prize}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners drawn.")
            for i, e in enumerate(winners, 1):
                lines.append(
                    f"  {i}. {e['name']} | ID: {e['employee_id']} | "
                    f"Dept: {e['employee_id'][:2]} | Points: {e['score']} | "
                    f"Tenure: {e['tenure']} months"
                )
            lines.append("")
        return "\n".join(lines) + "\n"

    def save_results(self):
        """Save draw results to a TXT file and return its path."""
        return self.file_utils.save_text(self.generate_results_content(), "draw_results")

    # ---------------------------------------------------------------- fairness
    def _unique_winners(self):
        winners = []
        seen = set()
        for winner_list in self.results.values():
            for e in winner_list:
                if e["employee_id"] not in seen:
                    seen.add(e["employee_id"])
                    winners.append(e)
        return winners

    def _compute_fairness(self, employees):
        total = len(employees)
        winners = self._unique_winners()
        n = len(winners)

        scores = [e["score"] for e in employees]
        pop_mean = sum(scores) / total if total else 0.0
        pop_var = sum((x - pop_mean) ** 2 for x in scores) / total if total else 0.0
        pop_sd = math.sqrt(pop_var)

        stats = {
            "total": total,
            "winner_count": n,
            "pop_mean": pop_mean,
            "pop_sd": pop_sd,
            "win_mean": None,
            "z": None,
            "p": None,
        }
        if n:
            win_mean = sum(w["score"] for w in winners) / n
            stats["win_mean"] = win_mean
            if pop_sd == 0:
                z = 0.0
            else:
                z = (win_mean - pop_mean) / (pop_sd / math.sqrt(n))
            stats["z"] = z
            # Two-sided p-value from the standard normal distribution
            stats["p"] = math.erfc(abs(z) / math.sqrt(2))

        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_win = Counter(w["employee_id"][:2] for w in winners)
        depts = sorted(set(dept_total) | set(dept_win))
        dept_rows = []
        for d in depts:
            head = dept_total.get(d, 0)
            won = dept_win.get(d, 0)
            head_ratio = head / total if total else 0.0
            win_ratio = won / n if n else 0.0
            dept_rows.append({
                "dept": d,
                "headcount": head,
                "headcount_ratio": head_ratio,
                "winners": won,
                "winner_ratio": win_ratio,
                "difference": win_ratio - head_ratio,
            })
        stats["dept_rows"] = dept_rows
        return stats

    def generate_report_content(self, employees):
        """Return the fairness report as text (used for the TXT file)."""
        stats = self._compute_fairness(employees)
        lines = [
            "=" * 60,
            "Lottery Fairness Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            f"Total employees: {stats['total']}",
            f"Total unique winners: {stats['winner_count']}",
            "",
            "[1] Participation points: Z-test (winners vs. overall mean)",
        ]
        if stats["winner_count"] == 0:
            lines.append("  No winners were drawn; test not performed.")
        else:
            lines.append(f"  Overall mean points: {stats['pop_mean']:.4f}")
            lines.append(f"  Overall std deviation (population): {stats['pop_sd']:.4f}")
            lines.append(f"  Winners mean points: {stats['win_mean']:.4f}")
            lines.append(f"  Z statistic: {stats['z']:.4f}")
            lines.append(f"  P-value (two-sided): {stats['p']:.4f}")
            if stats["p"] < 0.05:
                conclusion = ("Winners' mean points differ significantly from the overall "
                              "mean (p < 0.05).")
            else:
                conclusion = ("No significant difference detected between winners' mean "
                              "points and the overall mean (p >= 0.05).")
            lines.append(f"  Conclusion: {conclusion}")
        lines.append("")
        lines.append("[2] Department analysis (winner ratio vs. department proportion)")
        lines.append(
            f"  {'Dept':<6}{'Headcount':<11}{'HC Ratio':<11}"
            f"{'Winners':<9}{'Win Ratio':<11}{'Difference':<11}"
        )
        if not stats["dept_rows"]:
            lines.append("  (no data)")
        for row in stats["dept_rows"]:
            lines.append(
                f"  {row['dept']:<6}{row['headcount']:<11}"
                f"{row['headcount_ratio'] * 100:<10.2f}%"
                f"{row['winners']:<9}{row['winner_ratio'] * 100:<10.2f}%"
                f"{row['difference'] * 100:+.2f}%"
            )
        lines.append("")
        lines.append("[3] Draw results by prize")
        if not self.results:
            lines.append("  No draw results available.")
        for prize, winners in self.results.items():
            ids = ", ".join(w["employee_id"] for w in winners) or "none"
            lines.append(f"  {prize} ({len(winners)}): {ids}")
        return "\n".join(lines) + "\n"

    def display_fairness_report(self, employees):
        """Print the fairness report to the terminal."""
        print(self.generate_report_content(employees))

    def save_report(self, employees):
        """Save the fairness report to a TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self.file_utils.save_text(content, "fairness_report")
