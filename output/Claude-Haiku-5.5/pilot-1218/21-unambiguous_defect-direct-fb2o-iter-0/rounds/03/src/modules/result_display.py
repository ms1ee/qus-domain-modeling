"""Result presentation, fairness analysis, randomness marking and report generation."""

from collections import Counter
from datetime import datetime
import os
import time

from modules.stats import mean, population_std, z_test_mean, chi_square_test
from utils.file_utils import FileUtils

ALPHA = 0.05
REPORT_PREFIX = "lottery_result"
RESET = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]


def _department(employee_id):
    return employee_id[:2]


def _paint(text, color):
    return f"{color}{text}{RESET}" if color else text


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self):
        """Print colored results grouped by prize."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report (Z-test and Chi-squared test) in English."""
        analysis = self._analyze(employees)
        for line in self._fairness_lines(analysis):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report text (results + fairness report)."""
        analysis = self._analyze(employees)
        lines = [
            "Cheng Qingdao District 1 Lottery - Draw Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total participants: {len(employees)}",
            "",
        ]
        lines += self._result_lines(colored=False)
        lines.append("")
        lines += self._fairness_lines(analysis)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as lottery_result_YYYYMMDD_HHMMSS.txt in the current
        working directory and return its absolute path.

        If the file for the current second already exists, the method waits for
        the clock to advance so the timestamp format is preserved and no report
        is overwritten.
        """
        content = self.generate_report_content(employees)
        path = self._timestamped_path()
        while os.path.exists(path):
            time.sleep(0.2)
            path = self._timestamped_path()
        return self._file_utils.write_text(path, content)

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _timestamped_path():
        name = f"{REPORT_PREFIX}_{datetime.now():%Y%m%d_%H%M%S}.txt"
        return os.path.join(os.getcwd(), name)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _result_lines(self, colored):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        header_fmt = "  {:<5}{:<16}{:<14}{:<8}{:<10}{}"
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else ""
            lines.append(_paint(f"--- {prize_name} ({len(winners)} winner(s)) ---", color))
            if not winners:
                lines.append(_paint("  No winners (draw terminated or no candidates).", color))
                continue
            lines.append(_paint(header_fmt.format(
                "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(m)"), color))
            for position, winner in enumerate(winners, start=1):
                row = header_fmt.format(
                    position,
                    winner["name"],
                    winner["employee_id"],
                    _department(winner["employee_id"]),
                    winner["score"],
                    winner["tenure"],
                )
                lines.append(_paint(row, color))
        return lines

    def _analyze(self, employees):
        total = len(employees)
        winners = self._unique_winners()
        scores = [e["score"] for e in employees]
        analysis = {
            "total": total,
            "winner_count": len(winners),
            "overall_mean": mean(scores) if scores else 0.0,
            "population_sigma": population_std(scores) if scores else 0.0,
            "winner_mean": None,
            "z_test": None,
            "dept_rows": [],
            "chi_test": None,
            "small_expected": False,
            "mark": "",
            "verdict": "",
        }

        if winners:
            winner_scores = [w["score"] for w in winners]
            analysis["winner_mean"] = mean(winner_scores)
            analysis["z_test"] = z_test_mean(
                winner_scores, analysis["overall_mean"], analysis["population_sigma"])

        if employees and winners:
            sizes = Counter(_department(e["employee_id"]) for e in employees)
            wins = Counter(_department(w["employee_id"]) for w in winners)
            depts = sorted(sizes)
            expected = [len(winners) * sizes[d] / total for d in depts]
            observed = [wins.get(d, 0) for d in depts]
            analysis["dept_rows"] = [
                (d, sizes[d], wins.get(d, 0), exp) for d, exp in zip(depts, expected)
            ]
            analysis["chi_test"] = chi_square_test(observed, expected)
            analysis["small_expected"] = any(e < 5 for e in expected)

        analysis["mark"], analysis["verdict"] = self._mark(analysis)
        return analysis

    @staticmethod
    def _mark(analysis):
        """Randomness/fairness mark.

        PASS  - results look reasonable (no significant deviation).
        FAIL  - results look unreasonable (significant deviation found).
        INCONCLUSIVE - the tests cannot be computed from the available data.
        """
        if analysis["winner_count"] == 0:
            return "INCONCLUSIVE", "No winners to evaluate."
        z_test = analysis["z_test"]
        chi_test = analysis["chi_test"]
        failed = []
        missing = []
        if z_test is None:
            missing.append("Z-test (participation points)")
        elif z_test["p_value"] < ALPHA:
            failed.append("participation points (Z-test)")
        if chi_test is None:
            missing.append("Chi-squared test (departments)")
        elif chi_test["p_value"] < ALPHA:
            failed.append("department ratios (Chi-squared test)")
        if failed:
            return "FAIL", ("Results look unreasonable: significant deviation in "
                            + ", ".join(failed) + f" (alpha={ALPHA}). Review recommended.")
        if missing:
            return "INCONCLUSIVE", ("Not enough data for: " + ", ".join(missing) + ".")
        return "PASS", ("Results look reasonable: no significant deviation detected "
                        f"(alpha={ALPHA}).")

    def _fairness_lines(self, analysis):
        lines = ["=== Fairness Report ===",
                 f"Participants: {analysis['total']} | Distinct winners: {analysis['winner_count']}"]
        if analysis["winner_count"] == 0:
            lines.append("No winners to analyze.")
            lines.append(f"Randomness Mark: {analysis['mark']}")
            lines.append(f"Verdict: {analysis['verdict']}")
            return lines

        lines.append("")
        lines.append("[1] Participation points: winners' mean vs overall mean (Z-test)")
        lines.append(f"    Overall mean: {analysis['overall_mean']:.2f} | "
                     f"Population std: {analysis['population_sigma']:.2f} | "
                     f"Winners' mean: {analysis['winner_mean']:.2f}")
        z_test = analysis["z_test"]
        if z_test is None:
            lines.append("    Z-test: not computed (no winners).")
        else:
            lines.append(f"    Z-test: z={z_test['statistic']:.4f}, p={z_test['p_value']:.4f}")
            if z_test["p_value"] < ALPHA:
                lines.append("    Result: winners' mean differs significantly from the overall mean.")
            else:
                lines.append("    Result: no significant difference from the overall mean.")

        lines.append("")
        lines.append("[2] Department representation: winner ratio vs department proportion (Chi-squared test)")
        lines.append("    Dept   Size   Size%    Winners  Win%     Expected")
        total = analysis["total"]
        winners = analysis["winner_count"]
        for dept, size, win_count, expected in analysis["dept_rows"]:
            lines.append(f"    {dept:<6} {size:<6} {size / total * 100:6.2f}%  "
                         f"{win_count:<8} {win_count / winners * 100:6.2f}%  {expected:8.2f}")
        chi_test = analysis["chi_test"]
        if chi_test is None:
            lines.append("    Chi-squared test: not computed (at least 2 departments required).")
        else:
            lines.append(f"    Chi-squared test: chi2={chi_test['statistic']:.4f}, "
                         f"df={chi_test['df']}, p={chi_test['p_value']:.4f}")
            if chi_test["p_value"] < ALPHA:
                lines.append("    Result: department winner ratios deviate significantly from proportions.")
            else:
                lines.append("    Result: department winner ratios are consistent with proportions.")
        if analysis["small_expected"]:
            lines.append("    Note: some expected counts are below 5; chi-squared approximation is rough.")

        lines.append("")
        lines.append("Note: prizes weighted by points or tenure intentionally favor higher values, "
                     "so deviations in the points test are expected for such prizes.")
        lines.append(f"Randomness Mark: {analysis['mark']}")
        lines.append(f"Verdict: {analysis['verdict']}")
        return lines
