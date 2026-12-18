"""Result presentation, fairness verification and TXT report export."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

ALPHA = 0.05
REPORT_PREFIX = "lottery_report"
RESET_COLOR = "\033[0m"
PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")  # red, blue, green; others default


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: {prize name: [employee dicts]} in prize order."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with colors."""
        print("\n".join(self._result_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees) -> str:
        """Return the full text of the TXT report."""
        header = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "DRAW RESULTS",
            "=" * 60,
        ]
        body = self._result_lines(colored=False)
        footer = [""] + self._fairness_lines(employees)
        return "\n".join(header + body + footer) + "\n"

    def save_report(self, employees) -> str:
        """Save the report to output/lottery_report_<timestamp>.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path(REPORT_PREFIX)
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------ results text
    def _result_lines(self, colored: bool) -> list[str]:
        if not self._results:
            return ["No draw results available."]

        lines: list[str] = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            lines.append(self._paint(f"[{prize_name}] ({len(winners)} winner(s))", color, colored))
            if not winners:
                lines.append(self._paint("  No winners.", color, colored))
            else:
                header = f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
                lines.append(self._paint(header, color, colored))
                for idx, emp in enumerate(winners, start=1):
                    row = (
                        f"  {idx:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                        f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}"
                    )
                    lines.append(self._paint(row, color, colored))
            lines.append("")
        return lines

    @staticmethod
    def _paint(text: str, color: str, colored: bool) -> str:
        if colored and color:
            return f"{color}{text}{RESET_COLOR}"
        return text

    # ---------------------------------------------------------- fairness report
    def _unique_winners(self) -> list[dict]:
        seen: set[str] = set()
        unique: list[dict] = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees) -> list[str]:
        lines = ["FAIRNESS REPORT", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to analyze.")
            return lines

        total = len(employees)
        winner_count = len(winners)
        lines.append(f"Population size: {total}    Unique winners: {winner_count}")
        lines.append("")

        # Test 1: winners' mean participation points vs overall mean (one-sample t-test)
        population_mean = _mean([e["score"] for e in employees])
        winner_scores = [w["score"] for w in winners]
        winner_mean = _mean(winner_scores)
        lines.append("1. Participation points")
        lines.append(f"   Overall mean: {population_mean:.2f}    Winners' mean: {winner_mean:.2f}")
        p_t = None
        if winner_count < 2:
            lines.append("   t-test skipped: at least 2 winners are required.")
        else:
            t_stat, p_t = one_sample_t_test(winner_scores, population_mean)
            lines.append(
                f"   One-sample t-test: t = {t_stat:.4f}, df = {winner_count - 1}, "
                f"p-value = {p_t:.4f}"
            )
        lines.append("")

        # Test 2: department winner ratios vs department proportions (chi-square goodness of fit)
        pop_counts = Counter(e["employee_id"][:2] for e in employees)
        win_counts = Counter(w["employee_id"][:2] for w in winners)
        lines.append("2. Department representation")
        lines.append(f"   {'Dept':<8}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Win %':>10}")
        chi_square = 0.0
        for dept in sorted(pop_counts):
            pop = pop_counts[dept]
            observed = win_counts.get(dept, 0)
            expected = winner_count * pop / total
            chi_square += (observed - expected) ** 2 / expected
            lines.append(
                f"   {dept:<8}{pop:>10}{pop / total * 100:>9.2f}%{observed:>10}"
                f"{observed / winner_count * 100:>9.2f}%"
            )
        df = len(pop_counts) - 1
        p_chi = None
        if df > 0:
            p_chi = chi_square_p_value(chi_square, df)
            lines.append(
                f"   Chi-square goodness-of-fit: chi2 = {chi_square:.4f}, df = {df}, "
                f"p-value = {p_chi:.4f}"
            )
        else:
            lines.append("   Chi-square test skipped: only one department present.")
        lines.append("")

        # Verdict
        lines.append("Verdict")
        if p_t is None and p_chi is None:
            lines.append("   INCONCLUSIVE: insufficient data for statistical testing.")
        else:
            reasonable = all(p is None or p >= ALPHA for p in (p_t, p_chi))
            if reasonable:
                lines.append(
                    f"   RESULT: REASONABLE (no significant deviation detected at alpha = {ALPHA})."
                )
            else:
                lines.append(
                    f"   RESULT: REVIEW RECOMMENDED (significant deviation detected at alpha = {ALPHA})."
                )
        lines.append(
            "   Note: tests are approximate; with small samples or expected counts below 5, "
            "interpret results with caution."
        )
        return lines


# ---------------------------------------------------------------- statistics
def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def one_sample_t_test(sample: list[float], mu: float) -> tuple[float, float]:
    """Two-sided one-sample t-test. Returns (t statistic, p-value)."""
    n = len(sample)
    m = _mean(sample)
    variance = sum((x - m) ** 2 for x in sample) / (n - 1)
    sd = math.sqrt(variance)
    if sd == 0:
        if m == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, m - mu), 0.0
    t_stat = (m - mu) / (sd / math.sqrt(n))
    df = n - 1
    p_value = regularized_incomplete_beta(df / 2.0, 0.5, df / (df + t_stat * t_stat))
    return t_stat, p_value


def chi_square_p_value(chi2: float, df: int) -> float:
    """Upper-tail p-value of the chi-square distribution."""
    if chi2 <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)


def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 300
    eps = 3e-14
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 3e-14:
                break
        return 1.0 - total * math.exp(log_prefactor)
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
        if abs(delta - 1.0) < 3e-14:
            break
    return math.exp(log_prefactor) * h
