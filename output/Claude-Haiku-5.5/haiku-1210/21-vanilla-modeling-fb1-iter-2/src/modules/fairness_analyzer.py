"""Statistical fairness tests: Z-test on participation points, chi-square on departments."""

import math

SIGNIFICANCE_LEVEL = 0.05


def mean(values):
    return sum(values) / len(values)


def sample_std(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((x - m) ** 2 for x in values) / (n - 1))


def normal_two_sided_p(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(winner_scores, population_scores):
    """Z-test comparing the mean of winners with the overall population mean."""
    n = len(winner_scores)
    if n == 0 or not population_scores:
        return None
    population_mean = mean(population_scores)
    sigma = sample_std(population_scores)
    winner_mean = mean(winner_scores)
    if sigma == 0:
        z = 0.0
    else:
        z = (winner_mean - population_mean) / (sigma / math.sqrt(n))
    return {
        "test_type": "Z-test",
        "statistic": z,
        "p_value": normal_two_sided_p(z),
        "sample_mean": winner_mean,
        "population_mean": population_mean,
        "sample_size": n,
    }


def _gammainc_upper_regularized(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        # Series expansion for P(s, x); Q = 1 - P.
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    # Continued fraction (modified Lentz) for Q(s, x).
    tiny = 1e-300
    b = x + 1.0 - s
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - s)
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


def chi_square_survival(chi2, df):
    """P(X >= chi2) for a chi-square distribution with df degrees of freedom."""
    if df < 1:
        return 1.0
    return _gammainc_upper_regularized(df / 2.0, chi2 / 2.0)


def chi_square_test(winner_counts, headcounts):
    """Chi-square goodness-of-fit: winner distribution vs department headcount proportions."""
    total_headcount = sum(headcounts.values())
    total_winners = sum(winner_counts.get(dept, 0) for dept in headcounts)
    if total_winners == 0 or total_headcount == 0:
        return None

    chi2 = 0.0
    categories = 0
    for dept, headcount in headcounts.items():
        expected = total_winners * headcount / total_headcount
        if expected <= 0:
            continue
        observed = winner_counts.get(dept, 0)
        chi2 += (observed - expected) ** 2 / expected
        categories += 1

    df = categories - 1
    if df < 1:
        chi2 = 0.0
        p_value = 1.0
    else:
        p_value = chi_square_survival(chi2, df)
    return {
        "test_type": "Chi-square test",
        "statistic": chi2,
        "p_value": p_value,
        "degrees_of_freedom": df,
        "sample_size": total_winners,
    }


def build_fairness_analysis(winners, employees):
    """Compute all fairness statistics.

    Args:
        winners: list of unique winning employee dicts.
        employees: full employee list (dicts).

    Returns:
        dict with keys: z_test, chi_square, departments, consistent,
        winner_count, population_size; or None if there are no employees.
    """
    if not employees:
        return None

    population_scores = [e["score"] for e in employees]
    z_result = None
    if winners:
        z_result = z_test_mean([w["score"] for w in winners], population_scores)

    headcounts = {}
    for employee in employees:
        code = employee["employee_id"][:2]
        headcounts[code] = headcounts.get(code, 0) + 1
    winner_counts = {code: 0 for code in headcounts}
    for winner in winners:
        code = winner["employee_id"][:2]
        winner_counts[code] = winner_counts.get(code, 0) + 1
    chi_result = chi_square_test(winner_counts, headcounts)

    total_population = len(employees)
    total_winners = len(winners)
    departments = []
    for code in sorted(headcounts):
        headcount = headcounts[code]
        won = winner_counts.get(code, 0)
        departments.append({
            "code": code,
            "headcount": headcount,
            "headcount_ratio": headcount / total_population,
            "winners": won,
            "winner_ratio": (won / total_winners) if total_winners else 0.0,
        })

    tests = [t for t in (z_result, chi_result) if t is not None]
    consistent = bool(tests) and all(t["p_value"] > SIGNIFICANCE_LEVEL for t in tests)
    return {
        "z_test": z_result,
        "chi_square": chi_result,
        "departments": departments,
        "consistent": consistent,
        "winner_count": total_winners,
        "population_size": total_population,
    }
