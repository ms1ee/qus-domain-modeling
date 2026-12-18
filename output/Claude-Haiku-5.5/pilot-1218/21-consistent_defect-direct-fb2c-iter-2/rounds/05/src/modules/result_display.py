"""Result presentation, fairness testing and report generation."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import chi_square_sf, mean, two_sided_p_from_z


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default.
    COLORS = ["\033[91m", "\033[94m", "\033[92m"]
    SIGNIFICANCE_LEVEL = 0.05
    TITLE = "Cheng Qingdao District 1 Lottery System"

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (name, winners) in enumerate(self._results.items()):
            color = self._color_for(index)
            reset = self.RESET if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners.{reset}")
                continue
            for i, w in enumerate(winners, start=1):
                print(f"{color}  {i}. {w['name']} | ID: {w['employee_id']} | "
                      f"Dept: {w['employee_id'][:2]} | Points: {w['score']} | "
                      f"Tenure: {w['tenure']} months{reset}")
            print()

    def _color_for(self, index: int) -> str:
        return self.COLORS[index] if index < len(self.COLORS) else ""

    def display_fairness_report(self, employees: list[dict]) -> None:
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees: list[dict]) -> str:
        """Full text of the TXT report: results plus fairness report."""
        lines = [
            self.TITLE,
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=" * 20 + " Draw Results " + "=" * 20,
        ]
        if not self._results:
            lines.append("No draw results available.")
        for name, winners in self._results.items():
            lines.append(f"[{name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners.")
            for i, w in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. {w['name']} | ID: {w['employee_id']} | "
                    f"Dept: {w['employee_id'][:2]} | Points: {w['score']} | "
                    f"Tenure: {w['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path()
        self._file_utils.write_text(path, content)
        return path

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        stats = self._compute_fairness(employees)
        lines = ["", "=" * 20 + " Fairness Report " + "=" * 20]
        if stats["winner_count"] == 0 or not employees:
            lines.append("No winners to evaluate.")
            return lines

        lines.append(f"Total winner records: {stats['winner_count']}")
        lines.append("[Z-test - participation points of winners vs. all employees]")
        lines.append(f"  Mean points of winners: {stats['mean_winner']:.4f}")
        lines.append(f"  Mean points of all employees: {stats['mean_all']:.4f}")
        lines.append(f"  Z = {stats['z']:.4f}, p-value = {stats['z_p']:.4f}")
        lines.append(f"  {self._conclusion(stats['z_p'])}")

        lines.append("[Chi-squared test (chi2) - department winner ratio vs. headcount ratio]")
        lines.append(f"  {'Dept':<8}{'Headcount%':>12}{'Winner%':>12}"
                     f"{'Observed':>10}{'Expected':>12}")
        for row in stats["departments"]:
            lines.append(
                f"  {row['department']:<8}{row['headcount_share'] * 100:>11.2f}%"
                f"{row['winner_share'] * 100:>11.2f}%"
                f"{row['observed']:>10}{row['expected']:>12.4f}"
            )
        if stats["chi2"] is None:
            lines.append("  Chi-squared test not applicable (fewer than 2 departments).")
        else:
            lines.append(f"  Chi-squared = {stats['chi2']:.4f}, df = {stats['df']}, "
                         f"p-value = {stats['chi2_p']:.4f}")
            lines.append(f"  {self._conclusion(stats['chi2_p'])}")
        return lines

    def _conclusion(self, p_value: float) -> str:
        if p_value > self.SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    @staticmethod
    def _sample_std(values: list[float]) -> float:
        """Sample standard deviation (N-1 denominator)."""
        if len(values) < 2:
            return 0.0
        m = mean(values)
        return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))

    def _all_winner_records(self) -> list[dict]:
        """Every winning record across all prizes, in prize order."""
        return [w for group in self._results.values() for w in group]

    def _compute_fairness(self, employees: list[dict]) -> dict:
        winners = self._all_winner_records()
        stats = {
            "winner_count": len(winners),
            "mean_winner": None,
            "mean_all": None,
            "z": None,
            "z_p": None,
            "departments": [],
            "chi2": None,
            "chi2_p": None,
            "df": None,
        }
        if not winners or not employees:
            return stats

        all_scores = [float(e["score"]) for e in employees]
        win_scores = [float(w["score"]) for w in winners]
        mu = mean(all_scores)
        sigma = self._sample_std(all_scores)
        mean_winner = mean(win_scores)
        stats["mean_all"] = mu
        stats["mean_winner"] = mean_winner
        if sigma > 0:
            z = (mean_winner - mu) / (sigma / math.sqrt(len(winners)))
            p = two_sided_p_from_z(z)
        else:
            z, p = 0.0, 1.0
        stats["z"] = z
        stats["z_p"] = p

        total = len(employees)
        n_winners = len(winners)
        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_won = Counter(w["employee_id"][:2] for w in winners)
        rows = []
        chi2 = 0.0
        for dept in sorted(dept_total):
            share = dept_total[dept] / total
            expected = n_winners * share
            observed = dept_won.get(dept, 0)
            rows.append({
                "department": dept,
                "headcount_share": share,
                "winner_share": observed / n_winners,
                "observed": observed,
                "expected": expected,
            })
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
        stats["departments"] = rows

        df = len(dept_total) - 1
        if df >= 1:
            stats["chi2"] = chi2
            stats["df"] = df
            stats["chi2_p"] = chi_square_sf(chi2, df)
        return stats
