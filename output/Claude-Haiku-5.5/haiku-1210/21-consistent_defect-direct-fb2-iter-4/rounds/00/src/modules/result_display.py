"""Result visualization, fairness report generation and saving."""

import math
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats import chi_square_sf, mean, sample_std, z_test_two_tailed_p

SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    PRIZE_COLORS = {
        0: "\033[91m",  # First Prize: red
        1: "\033[94m",  # Second Prize: blue
        2: "\033[92m",  # Third Prize: green
    }
    RESET = "\033[0m"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of employee dicts."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def unique_winners(self):
        """Return unique winners (by employee ID) in prize order."""
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def display_results(self):
        """Print results grouped by prize with colors for the top three prizes."""
        if not self._results:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        print("\n========== 抽奖结果 ==========")
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS.get(index, "")
            reset = self.RESET if color else ""
            print(f"{color}=== {prize_name}（{len(winners)} 人）==={reset}")
            if not winners:
                print(f"{color}  （无人中奖）{reset}")
            else:
                print(f"{color}  序号 | 姓名 | 工号 | 部门 | 积分 | 工龄(月){reset}")
                for line in self._winner_rows(winners):
                    print(f"{color}{line}{reset}")
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._fairness_section(employees))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "== Draw Results ==",
        ]
        if not self._results:
            lines.append("No draw results.")
        for prize_name, winners in self._results.items():
            lines.append(f"[{prize_name}] winners: {len(winners)}")
            if not winners:
                lines.append("  (no winners)")
            for row in self._winner_rows(winners):
                lines.append(row)
            lines.append("")
        lines.append(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_report_path()
        self._file_utils.write_text(path, content)
        return path

    def compute_fairness(self, employees):
        """Compute Z-test and chi-square statistics for the current results."""
        if not employees:
            raise ValueError("Employee list is empty.")
        winners = self.unique_winners()
        all_scores = [e["score"] for e in employees]
        overall_mean = mean(all_scores)
        sigma = sample_std(all_scores)

        fairness = {
            "total": len(employees),
            "winner_count": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": None,
            "z": None,
            "p_z": None,
            "chi2": None,
            "dof": None,
            "p_chi2": None,
            "departments": [],
        }

        if winners:
            winner_mean = mean([w["score"] for w in winners])
            fairness["winner_mean"] = winner_mean
            if sigma > 0:
                z = (winner_mean - overall_mean) / (sigma / math.sqrt(len(winners)))
                p_z = z_test_two_tailed_p(z)
            else:
                z, p_z = 0.0, 1.0
            fairness["z"] = z
            fairness["p_z"] = p_z

        pop_counts = Counter(get_department(e["employee_id"]) for e in employees)
        win_counts = Counter(get_department(w["employee_id"]) for w in winners)
        total = len(employees)
        departments = sorted(pop_counts)
        rows = []
        chi2 = 0.0
        for dept in departments:
            pop = pop_counts[dept]
            ratio = pop / total
            expected = len(winners) * ratio
            observed = win_counts.get(dept, 0)
            win_ratio = (observed / len(winners)) if winners else 0.0
            rows.append({
                "dept": dept,
                "population": pop,
                "population_ratio": ratio,
                "winners": observed,
                "winner_ratio": win_ratio,
                "expected": expected,
            })
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
        fairness["departments"] = rows

        dof = len(departments) - 1
        if winners and dof >= 1:
            fairness["chi2"] = chi2
            fairness["dof"] = dof
            fairness["p_chi2"] = chi_square_sf(chi2, dof)
        return fairness

    def _fairness_section(self, employees):
        fairness = self.compute_fairness(employees)
        lines = ["== Fairness Report =="]
        lines.append(f"Total employees: {fairness['total']}")
        lines.append(f"Total unique winners: {fairness['winner_count']}")
        lines.append("")

        lines.append("Z-test (participation points, winners vs. overall):")
        if fairness["winner_mean"] is None:
            lines.append("  Not applicable: no winners.")
            z_consistent = None
        else:
            lines.append(f"  Overall mean points: {fairness['overall_mean']:.4f}")
            lines.append(f"  Winners mean points: {fairness['winner_mean']:.4f}")
            lines.append(f"  z = {fairness['z']:.4f}, p-value = {fairness['p_z']:.4f}")
            z_consistent = fairness["p_z"] > SIGNIFICANCE_LEVEL
            lines.append(f"  Result: {self._verdict(z_consistent)}")
        lines.append("")

        lines.append("Chi-square test (department winner ratio vs. department proportion):")
        if fairness["chi2"] is None:
            lines.append("  Not applicable: insufficient winners or departments.")
            chi_consistent = None
        else:
            lines.append(f"  {'Dept':<8}{'Staff':>8}{'Staff%':>10}{'Winners':>10}{'Win%':>10}{'Expected':>12}")
            for row in fairness["departments"]:
                lines.append(
                    f"  {row['dept']:<8}{row['population']:>8}"
                    f"{row['population_ratio'] * 100:>9.2f}%"
                    f"{row['winners']:>10}"
                    f"{row['winner_ratio'] * 100:>9.2f}%"
                    f"{row['expected']:>12.4f}"
                )
            lines.append(f"  chi2 = {fairness['chi2']:.4f}, df = {fairness['dof']}, "
                         f"p-value = {fairness['p_chi2']:.4f}")
            chi_consistent = fairness["p_chi2"] > SIGNIFICANCE_LEVEL
            lines.append(f"  Result: {self._verdict(chi_consistent)}")
        lines.append("")

        overall = [v for v in (z_consistent, chi_consistent) if v is not None]
        if overall:
            lines.append(f"Overall conclusion: {self._verdict(all(overall))}")
        else:
            lines.append("Overall conclusion: Not applicable (no winners).")
        return "\n".join(lines)

    @staticmethod
    def _verdict(consistent):
        if consistent:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"

    @staticmethod
    def _winner_rows(winners):
        rows = []
        for index, emp in enumerate(winners, start=1):
            rows.append(
                f"  {index:>3} | {emp['name']} | {emp['employee_id']} | "
                f"{get_department(emp['employee_id'])} | {emp['score']} | {emp['tenure']}"
            )
        return rows
