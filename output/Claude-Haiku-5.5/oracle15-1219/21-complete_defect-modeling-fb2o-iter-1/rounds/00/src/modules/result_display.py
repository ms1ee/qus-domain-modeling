"""Result presentation, fairness analysis (Z-test) and TXT report generation."""
import math
from collections import Counter
from datetime import datetime

from modules.employee_list import department_code
from utils.file_utils import FileUtils

RESET = "\033[0m"
# Position-based colors: First Prize red, Second Prize blue, Third Prize green, others default.
COLOR_BY_POSITION = ["\033[31m", "\033[34m", "\033[32m"]
DEFAULT_COLOR = ""

ROW_FORMAT = "{:<6}{:<16}{:<14}{:<12}{:>10}{:>16}"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT."""

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ---- helpers ----

    def _color_for(self, position):
        if position < len(COLOR_BY_POSITION):
            return COLOR_BY_POSITION[position]
        return DEFAULT_COLOR

    def _unique_winners(self):
        seen = {}
        for winners in self.results.values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())

    def _result_lines(self, colored):
        if not self.results:
            return ["No draw results."]
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self._color_for(position) if colored else DEFAULT_COLOR
            reset = RESET if colored and color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (Draw terminated: not enough candidates)")
            else:
                lines.append(color + "  " + ROW_FORMAT.format(
                    "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(mo)") + reset)
                for index, winner in enumerate(winners, start=1):
                    lines.append(color + "  " + ROW_FORMAT.format(
                        index,
                        winner["name"],
                        winner["employee_id"],
                        department_code(winner["employee_id"]),
                        winner["score"],
                        winner["tenure"],
                    ) + reset)
            lines.append("")
        return lines

    def compute_fairness(self, employees):
        """Compute Z-test statistics and department comparison for the winners."""
        total = len(employees)
        winners = self._unique_winners()
        winner_count = len(winners)
        scores = [emp["score"] for emp in employees]
        population_mean = sum(scores) / total if total else 0.0
        population_sd = (
            math.sqrt(sum((x - population_mean) ** 2 for x in scores) / total) if total else 0.0
        )
        stats = {
            "population_mean": population_mean,
            "population_sd": population_sd,
            "winner_count": winner_count,
            "winner_mean": None,
            "z": None,
            "p": None,
            "departments": [],
        }
        if winner_count > 0:
            winner_mean = sum(w["score"] for w in winners) / winner_count
            stats["winner_mean"] = winner_mean
            if population_sd > 0:
                z = (winner_mean - population_mean) / (population_sd / math.sqrt(winner_count))
                stats["z"] = z
                # Two-sided p-value: 2 * (1 - Phi(|z|)) == erfc(|z| / sqrt(2))
                stats["p"] = math.erfc(abs(z) / math.sqrt(2))

        population_counts = Counter(department_code(emp["employee_id"]) for emp in employees)
        winner_counts = Counter(department_code(w["employee_id"]) for w in winners)
        for code in sorted(population_counts):
            headcount = population_counts[code]
            won = winner_counts.get(code, 0)
            stats["departments"].append({
                "code": code,
                "headcount": headcount,
                "headcount_ratio": headcount / total if total else 0.0,
                "winners": won,
                "winner_ratio": won / winner_count if winner_count else 0.0,
            })
        return stats

    def _fairness_lines(self, employees):
        stats = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Total employees: {len(employees)}",
            f"Unique winners: {stats['winner_count']}",
            f"Overall mean points: {stats['population_mean']:.2f} "
            f"(standard deviation {stats['population_sd']:.2f})",
        ]
        if stats["winner_count"] == 0:
            lines.append("No winners to evaluate.")
        else:
            lines.append(f"Winners' mean points: {stats['winner_mean']:.2f}")
            if stats["z"] is None:
                lines.append("Z-test: not applicable (no variance in participation points).")
            else:
                lines.append(
                    f"Z-test (winners' mean vs overall mean): z = {stats['z']:.4f}, "
                    f"p-value = {stats['p']:.4f}"
                )
                if stats["p"] >= 0.05:
                    lines.append("Conclusion: no significant difference at alpha = 0.05.")
                else:
                    lines.append("Conclusion: significant difference at alpha = 0.05.")
        lines.append("Department comparison:")
        lines.append(f"  {'Dept':<8}{'Headcount':>10}{'Dept %':>10}{'Winners':>10}{'Winner %':>11}")
        for dept in stats["departments"]:
            lines.append(
                f"  {dept['code']:<8}{dept['headcount']:>10}"
                f"{dept['headcount_ratio'] * 100:>9.2f}%"
                f"{dept['winners']:>10}"
                f"{dept['winner_ratio'] * 100:>10.2f}%"
            )
        return lines

    # ---- public API ----

    def display_results(self):
        """Print results grouped by prize with per-prize colors."""
        print("\n".join(self._result_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results and fairness report)."""
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        body = self._result_lines(colored=False) + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the TXT report and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.make_timestamped_path("lottery_report")
        return self._file_utils.write_text(path, content)
