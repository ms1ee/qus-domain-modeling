"""Result presentation, fairness verification and report generation."""

import math
from datetime import datetime
from statistics import fmean, stdev

from modules.employee_manager import get_department
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green; others: default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]

ROW_HEADER = f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<7}{'Points':<9}{'Tenure(m)':<10}"


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def set_results(self, results) -> None:
        self._results = {name: [dict(w) for w in winners] for name, winners in results.items()}

    def display_results(self, color: bool = True) -> None:
        print(self._format_results(color=color))

    def _format_results(self, color: bool) -> str:
        if not self._results:
            return "No draw results available."
        lines = ["", "=== Draw results ==="]
        for pos, (prize_name, winners) in enumerate(self._results.items()):
            code = PRIZE_COLORS[pos] if (color and pos < len(PRIZE_COLORS)) else ""
            reset = RESET_COLOR if code else ""
            lines.append(f"{code}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{code}  (no winners: draw terminated or no candidates){reset}")
            else:
                lines.append(f"{code}  {ROW_HEADER}{reset}")
                for idx, w in enumerate(winners, start=1):
                    dept = get_department(w["employee_id"])
                    lines.append(
                        f"{code}  {idx:<6}{w['name']:<14}{w['employee_id']:<14}"
                        f"{dept:<7}{w['score']:<9}{w['tenure']:<10}{reset}"
                    )
            lines.append("")
        return "\n".join(lines)

    def _unique_winners(self) -> list[dict]:
        seen: set[str] = set()
        unique = []
        for winners in self._results.values():
            for w in winners:
                eid = str(w["employee_id"])
                if eid not in seen:
                    seen.add(eid)
                    unique.append(w)
        return unique

    # ------------------------------------------------------------------ #
    # Fairness
    # ------------------------------------------------------------------ #
    def _compute_fairness(self, employees) -> dict:
        all_scores = [float(e["score"]) for e in employees]
        population_size = len(all_scores)
        population_mean = fmean(all_scores) if all_scores else 0.0
        population_sd = stdev(all_scores) if population_size > 1 else 0.0

        winners = self._unique_winners()
        winner_count = len(winners)
        winner_mean = fmean([float(w["score"]) for w in winners]) if winners else None

        z_value = None
        p_value = None
        if winners and population_sd > 0:
            z_value = (winner_mean - population_mean) / (population_sd / math.sqrt(winner_count))
            p_value = math.erfc(abs(z_value) / math.sqrt(2))  # two-sided

        pop_counts: dict[str, int] = {}
        for e in employees:
            d = get_department(e["employee_id"])
            pop_counts[d] = pop_counts.get(d, 0) + 1
        win_counts: dict[str, int] = {}
        for w in winners:
            d = get_department(w["employee_id"])
            win_counts[d] = win_counts.get(d, 0) + 1

        dept_rows = []
        for dept in sorted(pop_counts):
            pop_share = pop_counts[dept] / population_size if population_size else 0.0
            wc = win_counts.get(dept, 0)
            win_share = wc / winner_count if winner_count else 0.0
            dept_rows.append(
                {
                    "dept": dept,
                    "headcount": pop_counts[dept],
                    "headcount_share": pop_share,
                    "winners": wc,
                    "winner_share": win_share,
                    "difference": win_share - pop_share,
                }
            )

        return {
            "population_size": population_size,
            "population_mean": population_mean,
            "population_sd": population_sd,
            "winner_count": winner_count,
            "winner_mean": winner_mean,
            "z": z_value,
            "p": p_value,
            "departments": dept_rows,
        }

    def _fairness_lines(self, employees) -> list[str]:
        f = self._compute_fairness(employees)
        bar = "=" * 70
        lines = [bar, "FAIRNESS REPORT", bar]
        lines.append(f"Participants: {f['population_size']}")
        lines.append(f"Unique winners: {f['winner_count']}")
        lines.append(
            f"Overall mean participation points: {f['population_mean']:.4f} "
            f"(std dev: {f['population_sd']:.4f})"
        )

        if f["winner_count"] == 0:
            lines.append("No winners were drawn; the mean-points Z-test is not applicable.")
        else:
            lines.append(f"Winners' mean participation points: {f['winner_mean']:.4f}")
            lines.append("")
            lines.append("Z-test: winners' mean points vs. overall mean")
            lines.append("  H0: winners are a random sample from all participants")
            if f["z"] is None:
                lines.append("  Z-test not computable (zero variance in participation points).")
            else:
                lines.append(f"  z = {f['z']:.4f}")
                lines.append(f"  two-sided p-value = {f['p']:.4f}")
                if f["p"] < 0.05:
                    lines.append("  Conclusion: significant difference at alpha = 0.05 (fairness concern).")
                else:
                    lines.append("  Conclusion: no significant difference at alpha = 0.05.")
                lines.append(
                    "  Note: population standard deviation is used; the test is an approximation."
                )

        lines.append("")
        lines.append("Department-wise comparison (winner share vs. headcount share):")
        header = (
            f"  {'Dept':<8}{'Headcount':<12}{'Headcount%':<13}"
            f"{'Winners':<10}{'Winner%':<11}{'Diff(pp)':<10}"
        )
        lines.append(header)
        for row in f["departments"]:
            lines.append(
                f"  {row['dept']:<8}{row['headcount']:<12}"
                f"{row['headcount_share'] * 100:<13.2f}"
                f"{row['winners']:<10}"
                f"{row['winner_share'] * 100:<11.2f}"
                f"{row['difference'] * 100:<+10.2f}"
            )
        lines.append(bar)
        return lines

    def display_fairness_report(self, employees) -> None:
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------------ #
    # File output
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees) -> str:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        parts = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            f"Generated at: {now}",
            "",
            self._format_results(color=False),
            "",
            "\n".join(self._fairness_lines(employees)),
            "",
        ]
        return "\n".join(parts)

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report")
        return self._file_utils.write_text(path, content)
