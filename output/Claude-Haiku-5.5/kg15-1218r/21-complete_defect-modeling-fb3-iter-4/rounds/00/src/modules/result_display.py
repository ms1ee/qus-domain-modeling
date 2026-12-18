"""Result presentation, fairness analysis and TXT report export."""
import math
import statistics
from collections import Counter
from datetime import datetime

from modules.employee_manager import department_code
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# Colors by draw position: First Prize red, Second Prize blue, Third Prize green.
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]
SIGNIFICANCE_LEVEL = 0.05


def _normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class ResultDisplay:
    """Displays draw results, computes the fairness report and saves TXT files."""

    def __init__(self, file_utils=None, use_color=True):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.use_color = use_color
        self.results = {}

    def set_results(self, results):
        """Store draw results (dict of prize name -> list of employees), keeping order."""
        self.results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------ result views
    def _result_blocks(self):
        blocks = []
        for index, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            lines = [f"=== {name} ({len(winners)} winners) ==="]
            if not winners:
                lines.append("  (no winners: draw terminated or insufficient candidates)")
            else:
                lines.append(
                    f"{'No.':<6}{'Name':<12}{'Employee ID':<14}"
                    f"{'Department':<12}{'Points':<10}{'Tenure(mo)':<12}"
                )
                for number, winner in enumerate(winners, start=1):
                    lines.append(
                        f"{number:<6}{winner['name']:<12}{winner['employee_id']:<14}"
                        f"{department_code(winner['employee_id']):<12}"
                        f"{winner['score']:<10}{winner['tenure']:<12}"
                    )
            blocks.append((color, lines))
        return blocks

    def display_results(self):
        """Print draw results grouped by prize with colors."""
        if not self.results:
            print("No draw results yet.")
            return
        for color, lines in self._result_blocks():
            for line in lines:
                if self.use_color and color:
                    print(f"{color}{line}{RESET_COLOR}")
                else:
                    print(line)
            print()

    # ---------------------------------------------------------------- fairness
    def _unique_winners(self):
        seen = set()
        winners = []
        for winner_list in self.results.values():
            for winner in winner_list:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        return winners

    def compute_fairness(self, employees):
        """Compute Z-test of winners' mean points and department ratio comparison."""
        winners = self._unique_winners()
        total = len(employees)
        scores = [e["score"] for e in employees]
        overall_mean = statistics.mean(scores) if scores else 0.0

        data = {
            "winner_count": len(winners),
            "winners_mean": None,
            "overall_mean": overall_mean,
            "z_score": None,
            "p_value": None,
            "department_rows": [],
        }

        if winners:
            winners_mean = statistics.mean(w["score"] for w in winners)
            data["winners_mean"] = winners_mean
            if total >= 2:
                sd = statistics.stdev(scores)
                if sd > 0:
                    z = (winners_mean - overall_mean) / (sd / math.sqrt(len(winners)))
                    p = 2.0 * (1.0 - _normal_cdf(abs(z)))
                else:
                    z, p = 0.0, 1.0
                data["z_score"] = z
                data["p_value"] = p

        dept_total = Counter(department_code(e["employee_id"]) for e in employees)
        dept_won = Counter(department_code(w["employee_id"]) for w in winners)
        rows = []
        for code in sorted(dept_total):
            headcount = dept_total[code]
            proportion = headcount / total if total else 0.0
            winner_count = dept_won.get(code, 0)
            winner_ratio = winner_count / len(winners) if winners else 0.0
            rows.append({
                "code": code,
                "headcount": headcount,
                "proportion": proportion,
                "winner_count": winner_count,
                "winner_ratio": winner_ratio,
            })
        data["department_rows"] = rows
        return data

    def _fairness_lines(self, employees):
        data = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total participants: {len(employees)}",
            f"Unique winners: {data['winner_count']}",
            f"Overall mean participation points: {data['overall_mean']:.2f}",
        ]
        if data["winners_mean"] is None:
            lines.append("No winners - mean comparison unavailable.")
        else:
            lines.append(f"Winners mean participation points: {data['winners_mean']:.2f}")

        if data["p_value"] is None:
            lines.append("Z-test: not available (need at least 2 participants and 1 winner).")
        else:
            z = data["z_score"]
            p = data["p_value"]
            lines.append(
                f"Z-test (winners' mean vs overall mean): z = {z:.4f}, two-sided p-value = {p:.4f}"
            )
            if p < SIGNIFICANCE_LEVEL:
                lines.append(
                    "Conclusion: significant difference detected (p < 0.05); "
                    "winners' mean points differ from the overall mean."
                )
            else:
                lines.append(
                    "Conclusion: no significant difference (p >= 0.05); "
                    "consistent with random selection."
                )
        lines.append(
            "Note: the Z-test uses the sample standard deviation of all participants' points."
        )
        lines.append("")
        lines.append("Department-wise comparison (winner ratio vs department proportion):")
        lines.append(
            f"{'Dept':<8}{'Headcount':>10}{'Proportion':>12}"
            f"{'Winners':>10}{'WinnerRatio':>13}{'Difference':>12}"
        )
        if not data["department_rows"]:
            lines.append("(no participants)")
        for row in data["department_rows"]:
            difference = row["winner_ratio"] - row["proportion"]
            lines.append(
                f"{row['code']:<8}{row['headcount']:>10}"
                f"{row['proportion'] * 100:>11.2f}%"
                f"{row['winner_count']:>10}"
                f"{row['winner_ratio'] * 100:>12.2f}%"
                f"{difference * 100:>+11.2f}%"
            )
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ----------------------------------------------------------- report/export
    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results and fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        if self.results:
            for _, block in self._result_blocks():
                lines.extend(block)
                lines.append("")
        else:
            lines.append("No draw results.")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path("lottery_report", "txt")
        self.file_utils.write_text_file(path, content)
        return path
