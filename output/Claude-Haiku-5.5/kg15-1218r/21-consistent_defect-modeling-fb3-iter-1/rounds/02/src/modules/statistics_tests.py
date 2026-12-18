"""Statistical tests used by the fairness report (standard library only)."""

import math
import statistics


SIGNIFICANCE_LEVEL = 0.05


def z_test_p_value(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def one_sample_z_test(sample_mean, population_mean, population_std, sample_size):
    """Z statistic comparing a sample mean with the population mean (known population std)."""
    if sample_size <= 0 or population_std <= 0:
        z = 0.0
    else:
        z = (sample_mean - population_mean) / (population_std / math.sqrt(sample_size))
    return z, z_test_p_value(z)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0

    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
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

    # Continued fraction (modified Lentz) for Q(a, x).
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_survival(chi2, df):
    """P(X >= chi2) for a chi-square distribution with df degrees of freedom."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_test(observed, expected):
    """Goodness-of-fit chi-square statistic, degrees of freedom and p-value."""
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
    df = max(len(observed) - 1, 0)
    return chi2, df, chi_square_survival(chi2, df)


def compute_fairness_metrics(population, winners):
    """Compute the fairness statistics.

    population: all employees (dicts with "employee_id", "score").
    winners: unique winners (dicts with the same keys).
    """
    population_count = len(population)
    winner_count = len(winners)
    result = {
        "available": False,
        "population_count": population_count,
        "winner_count": winner_count,
    }
    if population_count == 0 or winner_count == 0:
        return result

    population_scores = [float(e["score"]) for e in population]
    population_mean = statistics.fmean(population_scores)
    population_std = statistics.pstdev(population_scores)

    winner_scores = [float(e["score"]) for e in winners]
    winner_mean = statistics.fmean(winner_scores)
    z, z_p = one_sample_z_test(winner_mean, population_mean, population_std, winner_count)

    population_counts = {}
    for employee in population:
        code = employee["employee_id"][:2]
        population_counts[code] = population_counts.get(code, 0) + 1
    winner_counts = {}
    for winner in winners:
        code = winner["employee_id"][:2]
        winner_counts[code] = winner_counts.get(code, 0) + 1

    departments = []
    observed = []
    expected = []
    for code in sorted(population_counts):
        headcount = population_counts[code]
        won = winner_counts.get(code, 0)
        expect = winner_count * headcount / population_count
        departments.append({
            "code": code,
            "headcount": headcount,
            "population_ratio": headcount / population_count,
            "winners": won,
            "winner_ratio": won / winner_count,
            "expected": expect,
        })
        observed.append(won)
        expected.append(expect)

    chi2, df, chi_p = chi_square_test(observed, expected)
    consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL

    result.update({
        "available": True,
        "population_mean": population_mean,
        "winner_mean": winner_mean,
        "z": z,
        "z_p_value": z_p,
        "departments": departments,
        "chi2": chi2,
        "chi2_df": df,
        "chi2_p_value": chi_p,
        "consistent": consistent,
    })
    return result
