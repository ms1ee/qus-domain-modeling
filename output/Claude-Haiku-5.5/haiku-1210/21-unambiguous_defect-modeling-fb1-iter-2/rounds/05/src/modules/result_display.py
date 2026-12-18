"""Result presentation, fairness analysis and report export."""

import os
import tempfile
from collections import Counter
from datetime import datetime

from utils import stats_utils
from utils.file_utils import FileUtils

ALPHA = 0.05
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green
RESET_COLOR = "\033[0m"
REPORT_DIR = "reports"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(group) for name, group in results.items()}

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def display_results(self):
        print(self._format_results(use_color=True))

    def _format_results(self, use_color):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}[{prize_name}] ({len(winners)} winner(s)){reset}")
            if not winners:
                lines.append("  (no winners drawn)")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {winner['employee_id'][:2]} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _collect_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def compute_fairness(self, employees):
        """Compute the fairness statistics for the current results."""
        winners = self._collect_winners()
        all_points = [float(emp["score"]) for emp in employees]
        overall_mean = stats_utils.mean(all_points)
        winner_points = [float(w["score"]) for w in winners]
        winner_mean = stats_utils.mean(winner_points)

        t_stat, p_points = stats_utils.one_sample_t_test(winner_points, overall_mean)

        total = len(employees)
        headcount = Counter(emp["employee_id"][:2] for emp in employees)
        winner_counts = Counter(w["employee_id"][:2] for w in winners)
        n_winners = len(winners)

        dept_rows = []
        observed = []
        expected = []
        for code in sorted(headcount):
            count = headcount[code]
            ratio = count / total if total else 0.0
            obs = winner_counts.get(code, 0)
            share = obs / n_winners if n_winners else 0.0
            dept_rows.append(
                {"code": code, "headcount": count, "ratio": ratio, "winners": obs, "share": share}
            )
            exp = n_winners * ratio
            if exp > 0:
                observed.append(obs)
                expected.append(exp)

        chi2, p_dept, df = stats_utils.chi_square_goodness_of_fit(observed, expected)
        evaluated = n_winners > 0
        reasonable = evaluated and p_points >= ALPHA and p_dept >= ALPHA

        return {
            "winners_count": n_winners,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "t_statistic": t_stat,
            "p_points": p_points,
            "chi2": chi2,
            "df": df,
            "p_dept": p_dept,
            "dept_rows": dept_rows,
            "low_expected": any(e < 5 for e in expected),
            "evaluated": evaluated,
            "reasonable": reasonable,
            "generated_at": datetime.now(),
        }

    def _format_fairness(self, employees):
        report = self.compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        lines.append(f"Generated at: {report['generated_at'].strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Employees in pool: {len(employees)}")
        lines.append(f"Unique winners: {report['winners_count']}")
        lines.append("")
        lines.append("[1] Participation points: winners vs overall (one-sample t-test)")
        lines.append(f"  Winner mean points : {report['winner_mean']:.4f}")
        lines.append(f"  Overall mean points: {report['overall_mean']:.4f}")
        lines.append(f"  t-statistic        : {_fmt(report['t_statistic'])}")
        lines.append(f"  p-value            : {report['p_points']:.4f}")
        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion (chi-square goodness of fit)")
        lines.append("  Dept   Headcount  Headcount%  Winners  Winner%")
        for row in report["dept_rows"]:
            lines.append(
                f"  {row['code']:<6} {row['headcount']:>9} {row['ratio']:>10.2%} "
                f"{row['winners']:>8} {row['share']:>8.2%}"
            )
        lines.append(f"  chi-square         : {report['chi2']:.4f}")
        lines.append(f"  degrees of freedom : {report['df']}")
        lines.append(f"  p-value            : {report['p_dept']:.4f}")
        if report["low_expected"]:
            lines.append("  Note: some expected counts are below 5; chi-square results are approximate.")
        lines.append("")
        if not report["evaluated"]:
            lines.append("Conclusion: NOT EVALUATED (no winners were drawn)")
        elif report["reasonable"]:
            lines.append(
                "Conclusion: REASONABLE - no statistically significant deviation detected (alpha = 0.05)"
            )
        else:
            lines.append(
                "Conclusion: REVIEW RECOMMENDED - statistically significant deviation detected "
                "(alpha = 0.05). Points-weighted or tenure-weighted prizes are expected to "
                "favor some employees by design."
            )
        return "\n".join(lines)

    def display_fairness_report(self, employees):
        print(self._format_fairness(employees))

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "Algorithm: A-Res (weighted random sampling without replacement)",
            "",
        ]
        return (
            "\n".join(header)
            + "\n"
            + self._format_results(use_color=False)
            + "\n"
            + self._format_fairness(employees)
            + "\n"
        )

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        file_name = self._file_utils.build_timestamped_name("lottery_report", "txt")
        try:
            path = self._file_utils.unique_path(REPORT_DIR, file_name)
            return self._file_utils.write_text(path, content)
        except OSError:
            fallback_dir = os.path.join(tempfile.gettempdir(), REPORT_DIR)
            path = self._file_utils.unique_path(fallback_dir, file_name)
            return self._file_utils.write_text(path, content)


def _fmt(value):
    if value == float("inf"):
        return "inf"
    if value == float("-inf"):
        return "-inf"
    return f"{value:.4f}"
