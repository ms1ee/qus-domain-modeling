"""Result presentation and fairness verification."""

import math
import statistics
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import chi_square_survival, normal_two_sided_p


class ResultDisplay:
    """Displays draw results and fairness reports."""

    PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
    RESET = "\033[0m"
    SIGNIFICANCE = 0.05

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results: dict) -> None:
        """Store draw results: {prize name: [employee dicts]}."""
        self._results = {name: [dict(w) for w in winners] for name, winners in results.items()}

    # ----- result display -------------------------------------------------

    def display_results(self, use_color: bool = True) -> None:
        """Print winners grouped by prize with colors by prize rank."""
        for line in self._format_results(use_color):
            print(line)

    def _format_results(self, use_color: bool) -> list[str]:
        if not self._results:
            return ["No draw results available."]
        lines: list[str] = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            reset = ""
            if use_color and index < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[index]
                reset = self.RESET
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners (draw terminated for this prize).{reset}")
            for number, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {number}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner)} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    # ----- fairness report ------------------------------------------------

    def display_fairness_report(self, employees: list[dict]) -> None:
        """Print the fairness report."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees: list[dict]) -> str:
        """Return the full text content of the TXT report."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULTS",
            "=" * 60,
            "",
            "DRAW RESULTS",
            "-" * 60,
        ]
        lines.extend(self._format_results(use_color=False))
        lines.append("=" * 60)
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return the path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_results_file(content)

    # ----- helpers --------------------------------------------------------

    @staticmethod
    def _department(employee: dict) -> str:
        return str(employee["employee_id"])[:2]

    def _distinct_winners(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for winners in self._results.values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())

    def _verdict(self, p_value: float) -> str:
        if p_value > self.SIGNIFICANCE:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def _z_test(self, employees: list[dict], winners: list[dict]) -> dict | None:
        """Z-test: mean participation points of winners vs. overall mean."""
        n = len(employees)
        m = len(winners)
        if n < 2 or m == 0:
            return None
        scores = [e["score"] for e in employees]
        population_mean = statistics.mean(scores)
        sigma = statistics.pstdev(scores)
        if sigma == 0:
            return None
        winner_mean = statistics.mean(w["score"] for w in winners)
        z = (winner_mean - population_mean) / (sigma / math.sqrt(m))
        return {
            "population_mean": population_mean,
            "winner_mean": winner_mean,
            "z": z,
            "p": normal_two_sided_p(z),
        }

    def _chi_square_test(self, employees: list[dict], winners: list[dict]) -> dict | None:
        """Chi-square test: department winner counts vs. expected by headcount share."""
        total = len(employees)
        winner_total = len(winners)
        if total == 0 or winner_total == 0:
            return None
        population_counts = Counter(self._department(e) for e in employees)
        winner_counts = Counter(self._department(w) for w in winners)
        departments = sorted(population_counts)
        df = len(departments) - 1
        if df < 1:
            return None

        rows = []
        chi2 = 0.0
        for dept in departments:
            share = population_counts[dept] / total
            expected = winner_total * share
            observed = winner_counts.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            rows.append({
                "dept": dept,
                "share": share,
                "expected": expected,
                "observed": observed,
            })
        return {
            "rows": rows,
            "chi2": chi2,
            "df": df,
            "p": chi_square_survival(chi2, df),
        }

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        lines = ["FAIRNESS REPORT", "-" * 60]
        winners = self._distinct_winners()
        if not employees or not winners:
            lines.append("Insufficient data for fairness analysis.")
            return lines

        lines.append("1. Participation points: Z-test (winners vs. overall)")
        z_result = self._z_test(employees, winners)
        if z_result is None:
            lines.append("   Not available (zero variance or insufficient data).")
        else:
            lines.append(f"   Overall mean points : {z_result['population_mean']:.4f}")
            lines.append(f"   Winners mean points : {z_result['winner_mean']:.4f}")
            lines.append(f"   Z statistic         : {z_result['z']:.4f}")
            lines.append(f"   p-value (two-sided) : {z_result['p']:.4f}")
            lines.append(f"   Conclusion          : {self._verdict(z_result['p'])}")

        lines.append("")
        lines.append("2. Department ratio: Chi-square test, χ² (winners vs. headcount share)")
        chi_result = self._chi_square_test(employees, winners)
        if chi_result is None:
            lines.append("   Not available (fewer than two departments or no winners).")
        else:
            lines.append("   Dept | Headcount share | Expected winners | Observed winners")
            for row in chi_result["rows"]:
                lines.append(
                    f"   {row['dept']:<4} | {row['share']:>15.2%} | "
                    f"{row['expected']:>16.2f} | {row['observed']:>16d}"
                )
            lines.append(f"   χ² value            : {chi_result['chi2']:.4f}")
            lines.append(f"   Degrees of freedom  : {chi_result['df']}")
            lines.append(f"   p-value             : {chi_result['p']:.4f}")
            lines.append(f"   Conclusion          : {self._verdict(chi_result['p'])}")
        return lines
