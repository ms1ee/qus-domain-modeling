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
RESULT_FILE_PREFIX = "lottery_result"


def _normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x == 0:
        return 1.0
    eps = 1e-14
    fpmin = 1e-300
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (Lentz) for Q(a, x)
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def _chi2_survival(chi2, df):
    """P-value of a chi-squared statistic with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, chi2 / 2.0)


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
        """Compute Z-test (winners' mean points), Chi-squared test (department
        winner distribution) and an automatic randomness verdict."""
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
            "chi2": None,
            "chi2_df": None,
            "chi2_p_value": None,
            "randomness_pass": None,
            "department_rows": [],
        }

        if winners:
            winners_mean = statistics.mean(w["score"] for w in winners)
            data["winners_mean"] = winners_mean
            if total >= 1:
                sigma = statistics.pstdev(scores)
                if sigma > 0:
                    z = (winners_mean - overall_mean) / (sigma / math.sqrt(len(winners)))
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

        if winners and total > 0:
            chi2 = 0.0
            used = 0
            for row in rows:
                expected = len(winners) * row["proportion"]
                if expected > 0:
                    chi2 += (row["winner_count"] - expected) ** 2 / expected
                    used += 1
            df = used - 1
            data["chi2"] = chi2
            data["chi2_df"] = df
            data["chi2_p_value"] = _chi2_survival(chi2, df)

        z_p = data["p_value"]
        chi_p = data["chi2_p_value"]
        if z_p is not None and chi_p is not None:
            data["randomness_pass"] = z_p >= SIGNIFICANCE_LEVEL and chi_p >= SIGNIFICANCE_LEVEL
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

        lines.append("")
        lines.append("--- Z-test (winners' mean points vs overall mean) ---")
        if data["p_value"] is None:
            lines.append("Z-test: not available (need at least 1 winner and 1 participant).")
        else:
            z = data["z_score"]
            p = data["p_value"]
            lines.append(f"z = {z:.4f}, two-sided p-value = {p:.4f}")
            if p < SIGNIFICANCE_LEVEL:
                lines.append(
                    "Conclusion: significant difference (p < 0.05); "
                    "winners' mean points differ from the overall mean."
                )
            else:
                lines.append(
                    "Conclusion: no significant difference (p >= 0.05); "
                    "winners' mean points are consistent with the overall mean."
                )

        lines.append("")
        lines.append("--- Chi-squared test (department winner ratio vs department proportion) ---")
        if data["chi2_p_value"] is None:
            lines.append("Chi-squared test: not available (no winners).")
        else:
            lines.append(
                f"chi2 = {data['chi2']:.4f}, df = {data['chi2_df']}, "
                f"p-value = {data['chi2_p_value']:.4f}"
            )
            if data["chi2_p_value"] < SIGNIFICANCE_LEVEL:
                lines.append(
                    "Conclusion: winner distribution deviates significantly from department proportions."
                )
            else:
                lines.append(
                    "Conclusion: winner distribution is consistent with department proportions."
                )

        lines.append("")
        lines.append("--- Randomness verdict ---")
        if data["randomness_pass"] is None:
            lines.append("Verdict: UNDETERMINED (insufficient data).")
        elif data["randomness_pass"]:
            lines.append("Verdict: PASS - the draw is statistically consistent with randomness.")
        else:
            lines.append("Verdict: FAIL - the draw shows a statistically significant deviation.")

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
        """Save the results and fairness report as a TXT file and return its path.

        Filename format: lottery_result_YYYYMMDD_HHMMSS.txt
        """
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path(RESULT_FILE_PREFIX, "txt")
        self.file_utils.write_text_file(path, content)
        return path
