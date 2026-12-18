"""Result visualization, fairness report and TXT export."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import z_test_mean, chi_square_sf

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"

RESET_COLOR = "\033[0m"
PRIZE_COLORS = {
    0: "\033[31m",  # First prize: red
    1: "\033[34m",  # Second prize: blue
    2: "\033[32m",  # Third prize: green
}


def _department(employee):
    return str(employee["employee_id"])[:2]


def _verdict(p_value):
    return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    def show_results(self):
        print("\n".join(self._format_results(use_color=True)))

    def _format_results(self, use_color):
        if not self._results:
            return ["No draw results available."]

        header = f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}"
        lines = ["", "===== Draw Results ====="]
        for pos, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(pos, "") if use_color else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}--- {name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  No winners (draw terminated or insufficient candidates).{reset}")
            else:
                lines.append(f"{color}{header}{reset}")
                for idx, emp in enumerate(winners, start=1):
                    row = (
                        f"{idx:<6}{emp['name']:<14}{emp['employee_id']:<14}"
                        f"{_department(emp):<6}{emp['score']:<10}{emp['tenure']:<10}"
                    )
                    lines.append(f"{color}{row}{reset}")
            lines.append("")
        return lines

    # ------------------------------------------------------------------ #
    # Fairness
    # ------------------------------------------------------------------ #
    def compute_fairness(self, employees):
        all_wins = [w for winners in self._results.values() for w in winners]

        unique = {}
        for w in all_wins:
            unique.setdefault(w["employee_id"], w)
        unique_winners = list(unique.values())

        scores = [e["score"] for e in employees]
        population_mean = sum(scores) / len(scores) if scores else 0.0
        winner_mean = (
            sum(w["score"] for w in unique_winners) / len(unique_winners) if unique_winners else 0.0
        )
        z, p_z = z_test_mean([w["score"] for w in unique_winners], scores)

        total_employees = len(employees)
        dept_population = Counter(_department(e) for e in employees)
        dept_wins = Counter(_department(w) for w in all_wins)
        total_wins = len(all_wins)

        rows = []
        chi2 = 0.0
        for dept in sorted(dept_population):
            population_ratio = dept_population[dept] / total_employees
            expected = total_wins * population_ratio
            observed = dept_wins.get(dept, 0)
            winner_ratio = observed / total_wins if total_wins else 0.0
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            rows.append(
                {
                    "dept": dept,
                    "observed": observed,
                    "winner_ratio": winner_ratio,
                    "population_ratio": population_ratio,
                    "expected": expected,
                }
            )

        df = max(len(dept_population) - 1, 0)
        p_chi = chi_square_sf(chi2, df) if total_wins > 0 else 1.0

        return {
            "population_size": total_employees,
            "population_mean": population_mean,
            "winner_mean": winner_mean,
            "unique_winners": len(unique_winners),
            "z": z,
            "p_z": p_z,
            "departments": rows,
            "total_wins": total_wins,
            "chi2": chi2,
            "df": df,
            "p_chi": p_chi,
        }

    def _format_fairness_lines(self, employees):
        stats = self.compute_fairness(employees)
        lines = ["", "===== Fairness Report ====="]
        if stats["population_size"] == 0:
            lines.append("No employee data available.")
            return lines

        lines += [
            "",
            "[1] Participation points: Z-test (winners vs. overall population)",
            f"  Overall mean points : {stats['population_mean']:.2f}",
            f"  Winners mean points : {stats['winner_mean']:.2f}",
            f"  Unique winners      : {stats['unique_winners']}",
            f"  Z statistic         : {stats['z']:.4f}",
            f"  p-value             : {stats['p_z']:.4f}",
            f"  Result              : {_verdict(stats['p_z'])}",
            "",
            "[2] Department distribution: Chi-square test (winners vs. department proportions)",
            f"  {'Dept':<8}{'Winners':<10}{'Winner ratio':<16}{'Population ratio':<20}{'Expected':<10}",
        ]
        for row in stats["departments"]:
            lines.append(
                f"  {row['dept']:<8}{row['observed']:<10}"
                f"{row['winner_ratio'] * 100:>14.2f}%  "
                f"{row['population_ratio'] * 100:>16.2f}%  "
                f"{row['expected']:<10.2f}"
            )
        lines += [
            f"  χ² value            : {stats['chi2']:.4f}",
            f"  Degrees of freedom  : {stats['df']}",
            f"  p-value             : {stats['p_chi']:.4f}",
            f"  Result              : {_verdict(stats['p_chi'])}",
            "",
        ]
        if stats["p_z"] > SIGNIFICANCE_LEVEL and stats["p_chi"] > SIGNIFICANCE_LEVEL:
            overall = CONSISTENT_TEXT
        else:
            overall = "Deviation detected; review the draw results"
        lines.append(f"Overall conclusion: {overall}")
        return lines

    def display_fairness_report(self, employees):
        print("\n".join(self._format_fairness_lines(employees)))

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        lines += self._format_results(use_color=False)
        lines += self._format_fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_filename(prefix="LotteryResults")
        return self._file_utils.write_text(filename, content)
