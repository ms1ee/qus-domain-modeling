"""Result presentation, fairness analysis and report generation."""

from collections import Counter
from datetime import datetime

from modules.stats import mean, one_sample_t_test, chi_square_test
from utils.file_utils import FileUtils

ALPHA = 0.05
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
        """Print the fairness report in English."""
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
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_report_path("lottery_report")
        return self._file_utils.write_text(path, content)

    # ----- helpers -------------------------------------------------------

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
        analysis = {
            "total": total,
            "winner_count": len(winners),
            "overall_mean": mean([e["score"] for e in employees]) if employees else 0.0,
            "winner_mean": None,
            "mean_test": None,
            "dept_rows": [],
            "chi_test": None,
            "small_expected": False,
            "verdict": "",
        }

        if winners:
            winner_scores = [w["score"] for w in winners]
            analysis["winner_mean"] = mean(winner_scores)
            analysis["mean_test"] = one_sample_t_test(winner_scores, analysis["overall_mean"])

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

        analysis["verdict"] = self._verdict(analysis)
        return analysis

    @staticmethod
    def _verdict(analysis):
        if analysis["winner_count"] == 0:
            return "NO DATA - no winners to evaluate."
        mean_test = analysis["mean_test"]
        chi_test = analysis["chi_test"]
        problems = []
        inconclusive = []
        if mean_test is None:
            inconclusive.append("participation-points test")
        elif mean_test["p_value"] < ALPHA:
            problems.append("participation points")
        if chi_test is None:
            inconclusive.append("department chi-square test")
        elif chi_test["p_value"] < ALPHA:
            problems.append("department ratios")
        if problems:
            return ("REVIEW RECOMMENDED - significant deviation detected in: "
                    + ", ".join(problems) + f" (alpha={ALPHA}).")
        if inconclusive:
            return ("INCONCLUSIVE - not enough data for: " + ", ".join(inconclusive) + ".")
        return ("REASONABLE - no significant deviation from expectation detected "
                f"(alpha={ALPHA}).")

    def _fairness_lines(self, analysis):
        lines = ["=== Fairness Report ===",
                 f"Participants: {analysis['total']} | Distinct winners: {analysis['winner_count']}"]
        if analysis["winner_count"] == 0:
            lines.append("No winners to analyze.")
            lines.append(f"Verdict: {analysis['verdict']}")
            return lines

        lines.append("")
        lines.append("[1] Participation points: winners' mean vs overall mean")
        lines.append(f"    Overall mean: {analysis['overall_mean']:.2f} | "
                     f"Winners' mean: {analysis['winner_mean']:.2f}")
        mean_test = analysis["mean_test"]
        if mean_test is None:
            lines.append("    One-sample t-test: not computed (at least 2 winners required).")
        else:
            lines.append(f"    One-sample t-test: t={mean_test['statistic']:.4f}, "
                         f"df={mean_test['df']}, p={mean_test['p_value']:.4f}")
            if mean_test["p_value"] < ALPHA:
                lines.append("    Result: winners' mean differs significantly from the overall mean.")
            else:
                lines.append("    Result: no significant difference from the overall mean.")

        lines.append("")
        lines.append("[2] Department representation: winner ratio vs department proportion")
        lines.append("    Dept   Size   Size%    Winners  Win%     Expected")
        total = analysis["total"]
        winners = analysis["winner_count"]
        for dept, size, win_count, expected in analysis["dept_rows"]:
            lines.append(f"    {dept:<6} {size:<6} {size / total * 100:6.2f}%  "
                         f"{win_count:<8} {win_count / winners * 100:6.2f}%  {expected:8.2f}")
        chi_test = analysis["chi_test"]
        if chi_test is None:
            lines.append("    Chi-square test: not computed (at least 2 departments required).")
        else:
            lines.append(f"    Chi-square goodness-of-fit: chi2={chi_test['statistic']:.4f}, "
                         f"df={chi_test['df']}, p={chi_test['p_value']:.4f}")
            if chi_test["p_value"] < ALPHA:
                lines.append("    Result: department winner ratios deviate significantly from proportions.")
            else:
                lines.append("    Result: department winner ratios are consistent with proportions.")
        if analysis["small_expected"]:
            lines.append("    Note: some expected counts are below 5; chi-square approximation is rough.")

        lines.append("")
        lines.append("Note: prizes weighted by points or tenure intentionally favor higher values, "
                     "so deviations in the points test are expected for such prizes.")
        lines.append(f"Verdict: {analysis['verdict']}")
        return lines
