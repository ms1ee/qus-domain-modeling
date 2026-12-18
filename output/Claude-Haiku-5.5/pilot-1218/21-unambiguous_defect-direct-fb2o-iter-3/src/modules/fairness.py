"""Statistical fairness checks for lottery results (standard library only)."""
import math
import statistics
from collections import Counter

from modules.employee_manager import get_department


ALPHA = 0.05


# ---------------------------------------------------------------------- #
# p-value helpers
# ---------------------------------------------------------------------- #
def normal_two_sided_p(z):
    """Two-sided p-value of the standard normal distribution."""
    return max(0.0, min(1.0, math.erfc(abs(z) / math.sqrt(2.0))))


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


# ---------------------------------------------------------------------- #
# Fairness analysis
# ---------------------------------------------------------------------- #
def analyze_fairness(employees, winners, alpha=ALPHA):
    """Analyze whether winners are consistent with random draws.

    employees: full employee list (dicts with employee_id, score, tenure).
    winners: unique winners (dicts).

    Test 1 (points): Z-test comparing the mean participation points of the
    winners with the overall mean of all employees (sample standard deviation
    of winners used as sigma estimate; two-sided normal p-value).

    Test 2 (departments): Chi-squared goodness-of-fit test comparing the
    observed number of winners per department with the expected number
    (winners * department share of the population).

    Because two tests are combined into one verdict, the significance level
    is corrected with a Bonferroni adjustment: alpha / (number of tests).
    """
    population_n = len(employees)
    winners_n = len(winners)
    notes = []

    # ---- Z-test on participation points
    all_scores = [e["score"] for e in employees]
    overall_mean = statistics.mean(all_scores) if all_scores else 0.0
    winner_scores = [w["score"] for w in winners]
    score_test = {
        "overall_mean": overall_mean,
        "winner_mean": None,
        "winner_sd": None,
        "n": winners_n,
        "z": None,
        "p": None,
    }
    if winners_n == 0:
        notes.append("No winners: points Z-test not applicable.")
    else:
        score_test["winner_mean"] = statistics.mean(winner_scores)
    if winners_n < 2:
        notes.append("Fewer than 2 winners: points Z-test not computable.")
    else:
        sd = statistics.stdev(winner_scores)
        score_test["winner_sd"] = sd
        if sd == 0:
            notes.append("Winners have identical points: Z-test not computable.")
        else:
            z = (score_test["winner_mean"] - overall_mean) / (sd / math.sqrt(winners_n))
            score_test["z"] = z
            score_test["p"] = normal_two_sided_p(z)

    # ---- Chi-squared test on department proportions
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
        notes.append("Chi-squared department test not applicable.")
    else:
        dept_test["chi2"] = chi2
        dept_test["df"] = dept_df
        dept_test["p"] = chi_square_sf(chi2, dept_df)
        if small_expected:
            notes.append("Some expected department counts are below 5; "
                         "the chi-squared approximation is approximate.")

    # ---- Bonferroni-corrected significance level
    p_values = [p for p in (score_test["p"], dept_test["p"]) if p is not None]
    n_tests = len(p_values)
    alpha_adj = alpha / n_tests if n_tests else alpha
    if n_tests > 1:
        notes.append(f"Bonferroni-corrected significance level used: {alpha_adj:.4f} "
                     f"(family-wise alpha {alpha}, {n_tests} tests).")

    # ---- Randomness marking
    if not p_values:
        verdict = "INCONCLUSIVE"
    elif all(p >= alpha_adj for p in p_values):
        verdict = "PASS"
    else:
        verdict = "FAIL"

    return {
        "population_n": population_n,
        "winners_n": winners_n,
        "alpha": alpha_adj,
        "score_test": score_test,
        "dept_test": dept_test,
        "verdict": verdict,
        "notes": notes,
    }
