"""Statistical fairness checks for lottery results (standard library only)."""
import math
import statistics
from collections import Counter

from modules.employee_manager import get_department


# ---------------------------------------------------------------------- #
# Special functions for p-values
# ---------------------------------------------------------------------- #
def _gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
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
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return _gamma_q(df / 2.0, statistic / 2.0)


def _betacf(a, b, x):
    max_iter = 500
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


def _betai(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p(t, df):
    """Two-sided p-value of Student's t distribution."""
    if df <= 0:
        return 1.0
    x = df / (df + t * t)
    return max(0.0, min(1.0, _betai(df / 2.0, 0.5, x)))


# ---------------------------------------------------------------------- #
# Fairness analysis
# ---------------------------------------------------------------------- #
ALPHA = 0.05


def analyze_fairness(employees, winners, alpha=ALPHA):
    """Analyze whether winners are consistent with random draws.

    employees: full employee list (dicts with employee_id, score, tenure).
    winners: unique winners (dicts).
    Returns a dict describing both tests and an overall verdict.
    """
    population_n = len(employees)
    winners_n = len(winners)
    notes = []

    # ---- Participation points: one-sample t-test (winners vs overall mean)
    all_scores = [e["score"] for e in employees]
    overall_mean = statistics.mean(all_scores) if all_scores else 0.0
    winner_scores = [w["score"] for w in winners]
    score_test = {
        "overall_mean": overall_mean,
        "winner_mean": None,
        "winner_sd": None,
        "n": winners_n,
        "t": None,
        "df": None,
        "p": None,
    }
    if winners_n == 0:
        notes.append("No winners: points test not applicable.")
    else:
        score_test["winner_mean"] = statistics.mean(winner_scores)
    if winners_n < 2:
        notes.append("Fewer than 2 winners: points t-test not computable.")
    else:
        sd = statistics.stdev(winner_scores)
        score_test["winner_sd"] = sd
        if sd == 0:
            notes.append("Winners have identical points: t-test not computable.")
        else:
            t_stat = (score_test["winner_mean"] - overall_mean) / (sd / math.sqrt(winners_n))
            df = winners_n - 1
            score_test["t"] = t_stat
            score_test["df"] = df
            score_test["p"] = t_two_sided_p(t_stat, df)

    # ---- Department proportions: chi-square goodness of fit
    pop_counts = Counter(get_department(e["employee_id"]) for e in employees)
    win_counts = Counter(get_department(w["employee_id"]) for w in winners)
    dept_rows = []
    chi2 = 0.0
    small_expected = False
    for dept in sorted(pop_counts):
        pop_c = pop_counts[dept]
        share = pop_c / population_n if population_n else 0.0
        observed = win_counts.get(dept, 0)
        expected = winners_n * share
        if expected > 0:
            chi2 += (observed - expected) ** 2 / expected
        if 0 < expected < 5:
            small_expected = True
        dept_rows.append({
            "department": dept,
            "population": pop_c,
            "share": share,
            "observed": observed,
            "expected": expected,
        })
    dept_df = len(pop_counts) - 1
    dept_test = {"chi2": None, "df": None, "p": None, "rows": dept_rows}
    if winners_n == 0 or dept_df < 1:
        notes.append("Department chi-square test not applicable.")
    else:
        dept_test["chi2"] = chi2
        dept_test["df"] = dept_df
        dept_test["p"] = chi_square_sf(chi2, dept_df)
        if small_expected:
            notes.append("Some expected department counts are below 5; "
                         "chi-square approximation is approximate.")

    # ---- Verdict
    p_values = [p for p in (score_test["p"], dept_test["p"]) if p is not None]
    if not p_values:
        verdict = "INCONCLUSIVE"
    elif all(p >= alpha for p in p_values):
        verdict = "REASONABLE"
    else:
        verdict = "NOT REASONABLE"

    return {
        "population_n": population_n,
        "winners_n": winners_n,
        "alpha": alpha,
        "score_test": score_test,
        "dept_test": dept_test,
        "verdict": verdict,
        "notes": notes,
    }
