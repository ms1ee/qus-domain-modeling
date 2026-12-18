from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import mean, t_test_one_sample, chi_square_gof


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    ALPHA = 0.05
    COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
    RESET = "\033[0m"

    def __init__(self):
        self.results = {}
        self.prize_rules = []
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    def set_prize_rules(self, prizes):
        self.prize_rules = [dict(p) for p in prizes] if prizes else []

    # ----- helpers -------------------------------------------------------
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    @staticmethod
    def _dept(employee_id):
        return employee_id[:2]

    def _winner_table_lines(self, winners):
        header = f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Department':<12}{'Points':<9}{'Tenure(m)':<10}"
        lines = [header, "-" * len(header)]
        for i, e in enumerate(winners, start=1):
            lines.append(
                f"{i:<5}{e['name']:<14}{e['employee_id']:<14}"
                f"{self._dept(e['employee_id']):<12}{e['score']:<9}{e['tenure']:<10}"
            )
        return lines

    # ----- results -------------------------------------------------------
    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        print("\n=== DRAW RESULTS ===")
        for idx, (name, winners) in enumerate(self.results.items()):
            color = self.COLORS[idx] if idx < len(self.COLORS) else ""
            reset = self.RESET if color else ""
            print(f"\n{color}[{name}] - {len(winners)} winner(s){reset}")
            if not winners:
                print(f"{color}  No winners.{reset}")
                continue
            for line in self._winner_table_lines(winners):
                print(f"{color}{line}{reset}")

    # ----- fairness ------------------------------------------------------
    def _fairness_section(self, employees):
        lines = ["", "=== FAIRNESS REPORT ==="]
        winners = self._unique_winners()
        lines.append(f"Population size: {len(employees)}")
        lines.append(f"Unique winners: {len(winners)}")
        if not employees or not winners:
            lines.append("Not enough data to evaluate fairness (no winners).")
            lines.append("Verdict: NOT EVALUATED")
            return lines

        # Test 1: participation points, one-sample t-test against population mean.
        pop_scores = [float(e["score"]) for e in employees]
        win_scores = [float(e["score"]) for e in winners]
        pop_mean = mean(pop_scores)
        win_mean = mean(win_scores)
        t_stat, p_score = t_test_one_sample(win_scores, pop_mean)
        lines.append("")
        lines.append("[Test 1] Participation points: one-sample t-test")
        lines.append(f"  Overall mean points: {pop_mean:.2f}")
        lines.append(f"  Winners mean points: {win_mean:.2f}")
        lines.append(f"  Difference (winners - overall): {win_mean - pop_mean:+.2f}")
        if len(winners) < 2:
            lines.append("  Not applicable: at least 2 unique winners are required; p-value set to 1.0.")
        else:
            lines.append(
                f"  t = {t_stat:.4f}, df = {len(winners) - 1}, p-value = {p_score:.4f}"
            )

        # Test 2: department representation, chi-square goodness-of-fit.
        pop_counts = Counter(self._dept(e["employee_id"]) for e in employees)
        win_counts = Counter(self._dept(e["employee_id"]) for e in winners)
        total_pop = len(employees)
        n_win = len(winners)
        depts = sorted(pop_counts)
        probs = [pop_counts[d] / total_pop for d in depts]
        observed = [win_counts.get(d, 0) for d in depts]
        lines.append("")
        lines.append("[Test 2] Department representation: chi-square goodness-of-fit")
        lines.append("  Dept   Population ratio   Winner ratio   Winners   Expected")
        for d, pr, obs in zip(depts, probs, observed):
            lines.append(
                f"  {d:<6} {pr * 100:>14.2f}%  {obs / n_win * 100:>12.2f}%  "
                f"{obs:>7}  {n_win * pr:>8.2f}"
            )
        if len(depts) < 2:
            chi_stat, p_dept = 0.0, 1.0
            lines.append("  Not applicable: only one department is present; p-value set to 1.0.")
        else:
            chi_stat, p_dept = chi_square_gof(observed, probs)
            lines.append(
                f"  chi-square = {chi_stat:.4f}, df = {len(depts) - 1}, p-value = {p_dept:.4f}"
            )
            if any(n_win * pr < 5 for pr in probs):
                lines.append(
                    "  Note: some expected counts are below 5; the chi-square approximation "
                    "may be less accurate."
                )

        weighted = any(p.get("weight_rule", "equal") != "equal" for p in self.prize_rules)
        if weighted:
            lines.append("")
            lines.append(
                "Note: prizes using points or tenure weighting intentionally favor certain "
                "employees; deviations are expected under those rules."
            )

        reasonable = p_score >= self.ALPHA and p_dept >= self.ALPHA
        lines.append("")
        if reasonable:
            lines.append("Verdict: REASONABLE - no statistically significant deviation detected (alpha = 0.05).")
        else:
            lines.append("Verdict: REVIEW RECOMMENDED - statistically significant deviation detected (alpha = 0.05).")
        return lines

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_section(employees)))

    # ----- file output ---------------------------------------------------
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== DRAW RESULTS ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        else:
            for idx, (name, winners) in enumerate(self.results.items(), start=1):
                lines.append("")
                lines.append(f"[{idx}] {name} - {len(winners)} winner(s)")
                if not winners:
                    lines.append("  No winners.")
                else:
                    lines.extend(self._winner_table_lines(winners))
        lines.extend(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report")
        return self._file_utils.write_text(path, content)
