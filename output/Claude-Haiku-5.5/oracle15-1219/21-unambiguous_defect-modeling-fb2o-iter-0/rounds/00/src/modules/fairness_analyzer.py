"""Statistical fairness analysis: one-sample t-test and chi-square goodness-of-fit.

Only the standard library is used. The p-values are computed from the regularized
incomplete beta function (Student t) and the regularized incomplete gamma function (chi-square).
"""

import math
from datetime import datetime

ALPHA = 0.05
_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 300


# ---------------------------------------------------------------------- special functions
def _betacf(a, b, x):
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            break
    return h


def regularized_incomplete_beta(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                 + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def t_two_sided_p(t_value, df):
    x = df / (df + t_value * t_value)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def chi_square_survival(statistic, df):
    return regularized_gamma_q(df / 2.0, statistic / 2.0)


# ---------------------------------------------------------------------- analyzer
class FairnessAnalyzer:
    """Computes the fairness analysis for a completed draw."""

    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    @staticmethod
    def _mean(values):
        return sum(values) / len(values)

    def analyze(self, employees, results):
        notes = []
        analysis = {
            "generated_at": datetime.now(),
            "overall_mean": 0.0,
            "winner_count": 0,
            "winner_mean": None,
            "t_test": None,
            "department_rows": [],
            "chi_test": None,
            "notes": notes,
            "verdict": "",
            "reasonable": False,
        }
        if employees:
            analysis["overall_mean"] = self._mean([e["score"] for e in employees])

        winners = [winner for winners_list in results.values() for winner in winners_list]
        analysis["winner_count"] = len(winners)
        if not winners:
            analysis["verdict"] = "NO DATA - no winners to analyze"
            return analysis

        winner_scores = [winner["score"] for winner in winners]
        analysis["winner_mean"] = self._mean(winner_scores)
        analysis["t_test"] = self._one_sample_t(winner_scores, analysis["overall_mean"], notes)
        analysis["department_rows"] = self._department_rows(employees, winners)
        analysis["chi_test"] = self._chi_square(analysis["department_rows"], len(winners), notes)
        analysis["verdict"], analysis["reasonable"] = self._verdict(
            analysis["t_test"], analysis["chi_test"])
        return analysis

    def _one_sample_t(self, sample, mu, notes):
        n = len(sample)
        if n < 2:
            notes.append("t-test not performed: at least 2 winners are required.")
            return None
        mean_value = self._mean(sample)
        variance = sum((x - mean_value) ** 2 for x in sample) / (n - 1)
        std_dev = math.sqrt(variance)
        if std_dev == 0.0:
            notes.append("t-test not performed: winners' participation points have zero variance.")
            return None
        t_value = (mean_value - mu) / (std_dev / math.sqrt(n))
        df = n - 1
        p_value = t_two_sided_p(t_value, df)
        return {
            "testName": "One-sample t-test (winners' mean points vs. overall mean)",
            "statistic": t_value,
            "pValue": p_value,
            "significanceLevel": ALPHA,
            "degreesOfFreedom": df,
        }

    def _department_rows(self, employees, winners):
        total_employees = len(employees)
        headcount = {}
        for employee in employees:
            code = self.department_code(employee["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1
        win_counts = {}
        for winner in winners:
            code = self.department_code(winner["employee_id"])
            win_counts[code] = win_counts.get(code, 0) + 1

        total_winners = len(winners)
        rows = []
        for code in sorted(headcount):
            count = headcount[code]
            wins = win_counts.get(code, 0)
            rows.append({
                "code": code,
                "headcount": count,
                "proportion": count / total_employees,
                "winners": wins,
                "winner_ratio": wins / total_winners,
                "expected": None,
            })
        return rows

    def _chi_square(self, rows, total_winners, notes):
        if len(rows) < 2:
            notes.append("Chi-square test not performed: only one department is present.")
            return None
        statistic = 0.0
        small_expected = False
        for row in rows:
            expected = total_winners * row["proportion"]
            row["expected"] = expected
            if expected < 5.0:
                small_expected = True
            statistic += (row["winners"] - expected) ** 2 / expected
        if small_expected:
            notes.append("Some expected counts are below 5; the chi-square approximation may be unreliable.")
        df = len(rows) - 1
        p_value = chi_square_survival(statistic, df)
        return {
            "testName": "Chi-square goodness-of-fit (department winner counts vs. headcount proportions)",
            "statistic": statistic,
            "pValue": p_value,
            "significanceLevel": ALPHA,
            "degreesOfFreedom": df,
        }

    @staticmethod
    def _verdict(t_test, chi_test):
        p_values = []
        if t_test is not None:
            p_values.append(t_test["pValue"])
        if chi_test is not None:
            p_values.append(chi_test["pValue"])
        if not p_values:
            return "INCONCLUSIVE - not enough data for statistical tests", False
        if all(p >= ALPHA for p in p_values):
            return "REASONABLE - no statistically significant deviation detected (alpha = 0.05)", True
        return "REVIEW RECOMMENDED - statistically significant deviation detected (alpha = 0.05)", False
