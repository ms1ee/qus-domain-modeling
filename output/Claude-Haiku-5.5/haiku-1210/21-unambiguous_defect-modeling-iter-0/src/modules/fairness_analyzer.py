"""Statistical fairness checks for lottery results (standard library only).

- Points test: one-sample two-sided t-test comparing the mean participation points
  of winners with the overall mean.
- Department test: chi-square goodness-of-fit test comparing winner counts per
  department with the expected counts given by department headcount proportions.
"""

import math
from collections import Counter
from dataclasses import dataclass, field


ALPHA = 0.05
_EPS = 1e-300


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    proportion: float
    winners: int
    winner_share: float


@dataclass
class FairnessResult:
    winner_count: int
    mean_winners: float
    mean_overall: float
    t_statistic: float
    mean_p_value: float
    chi_square: float
    department_df: int
    department_p_value: float
    departments: list = field(default_factory=list)
    is_reasonable: bool = True


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _department_of(employee):
    return employee["employee_id"][:2]


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    max_iter = 300
    eps = 3e-14
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _EPS:
        d = _EPS
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _EPS:
            d = _EPS
        c = 1.0 + aa / c
        if abs(c) < _EPS:
            c = _EPS
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _EPS:
            d = _EPS
        c = 1.0 + aa / c
        if abs(c) < _EPS:
            c = _EPS
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betainc(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _gammaincc(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    b = x + 1.0 - s
    c = 1.0 / _EPS
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < _EPS:
            d = _EPS
        c = b + an / c
        if abs(c) < _EPS:
            c = _EPS
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(log_prefix) * h


def _t_two_sided_p(t, df):
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return _betainc(df / 2.0, 0.5, x)


def _chi_square_sf(chi2, df):
    if df <= 0:
        return 1.0
    return _gammaincc(df / 2.0, chi2 / 2.0)


class FairnessAnalyzer:
    """Computes the fairness statistics used by the fairness report."""

    def __init__(self, alpha=ALPHA):
        self.alpha = alpha

    def analyze(self, employees, winners):
        """employees: full employee list; winners: flat list of winning employee dicts
        (one entry per win). Returns a FairnessResult."""
        mean_overall = _mean([e["score"] for e in employees])
        winner_scores = [w["score"] for w in winners]
        mean_winners = _mean(winner_scores)

        t_stat, p_mean = self._mean_test(winner_scores, mean_overall)
        departments, chi2, df, p_dept = self._department_test(employees, winners)

        is_reasonable = p_mean >= self.alpha and p_dept >= self.alpha
        return FairnessResult(
            winner_count=len(winners),
            mean_winners=mean_winners,
            mean_overall=mean_overall,
            t_statistic=t_stat,
            mean_p_value=p_mean,
            chi_square=chi2,
            department_df=df,
            department_p_value=p_dept,
            departments=departments,
            is_reasonable=is_reasonable,
        )

    def _mean_test(self, sample, mu):
        n = len(sample)
        if n < 2:
            return 0.0, 1.0  # not testable with fewer than two winners
        mean = _mean(sample)
        variance = sum((x - mean) ** 2 for x in sample) / (n - 1)
        std = math.sqrt(variance)
        if std == 0.0:
            if mean == mu:
                return 0.0, 1.0
            return math.inf, 0.0
        t_stat = (mean - mu) / (std / math.sqrt(n))
        return t_stat, _t_two_sided_p(t_stat, n - 1)

    def _department_test(self, employees, winners):
        total_employees = len(employees)
        headcount = Counter(_department_of(e) for e in employees)
        winner_counts = Counter(_department_of(w) for w in winners)
        total_winners = len(winners)

        rows = []
        for code in sorted(headcount):
            count = headcount[code]
            proportion = count / total_employees if total_employees else 0.0
            wins = winner_counts.get(code, 0)
            share = wins / total_winners if total_winners else 0.0
            rows.append(DepartmentRow(code, count, proportion, wins, share))

        k = len(rows)
        if k < 2 or total_winners == 0:
            return rows, 0.0, max(k - 1, 0), 1.0

        chi2 = 0.0
        for row in rows:
            expected = total_winners * row.proportion
            if expected > 0:
                chi2 += (row.winners - expected) ** 2 / expected
        df = k - 1
        return rows, chi2, df, _chi_square_sf(chi2, df)
