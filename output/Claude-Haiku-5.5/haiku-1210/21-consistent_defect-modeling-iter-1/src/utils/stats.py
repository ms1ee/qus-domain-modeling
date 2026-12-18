"""Statistical helpers: department grouping, Z-test, chi-square test and fairness report data."""

import math
import statistics


def department_code(employee_id):
    """Department code is the first 2 digits (characters) of the employee ID."""
    return employee_id[:2]


def department_headcounts(employees):
    """Return a dict mapping department code to headcount, sorted by code."""
    counts = {}
    for employee in employees:
        code = department_code(employee["employee_id"])
        counts[code] = counts.get(code, 0) + 1
    return dict(sorted(counts.items()))


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for the lower regularized function P(a, x)
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        lower = total * math.exp(log_prefix)
        return max(0.0, 1.0 - lower)

    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return min(1.0, math.exp(log_prefix) * h)


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0 or x <= 0:
        return 1.0
    return _gammaincc(df / 2.0, x / 2.0)


def mean_z_test(sample_scores, population_scores):
    """One-sample Z-test of the sample mean against the population mean.

    Returns (z statistic, two-sided p-value).
    """
    n = len(sample_scores)
    if n == 0 or len(population_scores) < 2:
        return 0.0, 1.0
    mu = statistics.fmean(population_scores)
    sigma = statistics.pstdev(population_scores)
    if sigma == 0:
        return 0.0, 1.0
    sample_mean = statistics.fmean(sample_scores)
    z = (sample_mean - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value


def department_chi_square(employees, winners):
    """Chi-square goodness-of-fit: winner counts per department vs department proportions.

    Returns (chi2 value, degrees of freedom, p-value, per-department details).
    """
    headcounts = department_headcounts(employees)
    total = len(employees)
    winner_total = len(winners)

    observed_counts = {code: 0 for code in headcounts}
    for winner in winners:
        observed_counts[department_code(winner["employee_id"])] = (
            observed_counts.get(department_code(winner["employee_id"]), 0) + 1
        )

    details = []
    for code, headcount in headcounts.items():
        proportion = headcount / total if total else 0.0
        expected = winner_total * proportion
        details.append({
            "code": code,
            "headcount": headcount,
            "proportion": proportion,
            "observed": observed_counts.get(code, 0),
            "expected": expected,
        })

    categories = [d for d in details if d["expected"] > 0]
    df = len(categories) - 1
    if winner_total == 0 or df < 1:
        return 0.0, max(df, 0), 1.0, details

    chi2 = sum((d["observed"] - d["expected"]) ** 2 / d["expected"] for d in categories)
    p_value = chi_square_sf(chi2, df)
    return chi2, df, p_value, details


def compute_fairness(employees, winners):
    """Compute fairness statistics. Winners are de-duplicated by employee ID."""
    unique = {}
    for winner in winners:
        unique.setdefault(winner["employee_id"], winner)
    unique_winners = list(unique.values())

    population_scores = [employee["score"] for employee in employees]
    winner_scores = [winner["score"] for winner in unique_winners]

    z, z_p = mean_z_test(winner_scores, population_scores)
    chi2, df, chi_p, details = department_chi_square(employees, unique_winners)

    winner_mean = statistics.fmean(winner_scores) if winner_scores else None
    population_mean = statistics.fmean(population_scores) if population_scores else 0.0

    return {
        "winner_count": len(unique_winners),
        "winner_mean": winner_mean,
        "population_mean": population_mean,
        "z": z,
        "z_p": z_p,
        "chi2": chi2,
        "df": df,
        "chi_p": chi_p,
        "details": details,
        "consistent": z_p > 0.05 and chi_p > 0.05,
    }
