"""Result presentation, fairness reporting and report export."""

from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import (
    ALPHA,
    chi_square_test,
    department_of,
    z_test_mean,
)

RESET = "\033[0m"
# Colors by prize order: first red, second blue, third green, others default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
REPORT_DIR = "results"


def _verdict(p_value):
    if p_value > ALPHA:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def _all_winners(self):
        winners = []
        for lst in self._results.values():
            winners.extend(lst)
        return winners

    # ----- results ------------------------------------------------------
    def _result_lines(self, use_color):
        lines = []
        for idx, (prize, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[idx] if use_color and idx < len(PRIZE_COLORS) else ""
            reset = RESET if color else ""
            lines.append(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners)")
            for i, e in enumerate(winners, 1):
                lines.append(
                    f"{color}  {i}. Name: {e['name']} | ID: {e['employee_id']} | "
                    f"Dept: {department_of(e['employee_id'])} | Points: {e['score']} | "
                    f"Tenure: {e['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def display_results(self):
        if not self._results:
            print("No draw results available.")
            return
        print("\n----- Draw Results -----")
        print("\n".join(self._result_lines(use_color=True)))

    # ----- fairness -----------------------------------------------------
    def _fairness_lines(self, employees):
        winners = self._all_winners()
        lines = ["----- Fairness Report -----", f"Total winning entries: {len(winners)}"]
        if not winners or not employees:
            lines.append("No winners to evaluate.")
            return lines

        win_scores = [w["score"] for w in winners]
        all_scores = [e["score"] for e in employees]
        mean_win = sum(win_scores) / len(win_scores)
        mean_all = sum(all_scores) / len(all_scores)
        z, p_z = z_test_mean(win_scores, all_scores)

        lines.append("")
        lines.append("[1] Participation points: winners vs overall (Z-test)")
        lines.append(f"  Mean points of winners: {mean_win:.4f}")
        lines.append(f"  Overall mean points:    {mean_all:.4f}")
        lines.append(f"  Z = {z:.4f}, p-value = {p_z:.4f}")
        lines.append(f"  Result: {_verdict(p_z)}")

        pop_counts = {}
        for e in employees:
            d = department_of(e["employee_id"])
            pop_counts[d] = pop_counts.get(d, 0) + 1
        win_counts = {d: 0 for d in pop_counts}
        for w in winners:
            win_counts[department_of(w["employee_id"])] += 1

        depts = sorted(pop_counts)
        total_pop = len(employees)
        total_win = len(winners)
        observed = [win_counts[d] for d in depts]
        proportions = [pop_counts[d] / total_pop for d in depts]
        chi2, df, p_chi = chi_square_test(observed, proportions)

        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion (Chi-square)")
        lines.append(f"  Chi-square χ² = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
        lines.append(f"  Result: {_verdict(p_chi)}")
        lines.append("")
        lines.append(f"  {'Dept':<6}{'Winners':>9}{'Win%':>10}{'Headcount':>11}{'Pop%':>10}")
        for d in depts:
            lines.append(
                f"  {d:<6}{win_counts[d]:>9}"
                f"{win_counts[d] / total_win * 100:>9.2f}%"
                f"{pop_counts[d]:>11}"
                f"{pop_counts[d] / total_pop * 100:>9.2f}%"
            )

        lines.append("")
        if p_z > ALPHA and p_chi > ALPHA:
            lines.append("Overall conclusion: Statistically consistent with randomness")
        else:
            lines.append("Overall conclusion: Deviation detected (see p-values above)")
        return lines

    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_lines(employees)))

    # ----- export -------------------------------------------------------
    def generate_report_content(self, employees):
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "",
            "----- Draw Results -----",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_filename("LotteryResults", datetime.now())
        return self._file_utils.write_to_directory(content, REPORT_DIR, filename)
