"""Statistical helper functions used by the fairness report."""
import math


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    return sum(values) / len(values)


def sample_std(values):
    """Sample standard deviation (n-1 denominator)."""
    count = len(values)
    if count < 2:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((v - avg) ** 2 for v in values) / (count - 1))


def z_test_mean(sample, population):
    """Two-sided Z-test of the sample mean against the population mean.

    Returns a dict with keys statistic, p_value, sample_mean, population_mean,
    or None when the test cannot be computed.
    """
    if not sample or len(population) < 2:
        return None
    population_mean = mean(population)
    sigma = sample_std(population)
    if sigma == 0:
        return None
    sample_mean = mean(sample)
    z = (sample_mean - population_mean) / (sigma / math.sqrt(len(sample)))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return {
        "statistic": z,
        "p_value": p_value,
        "sample_mean": sample_mean,
        "population_mean": population_mean,
    }


def _gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for the lower regularized function P(a, x).
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p_lower = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p_lower)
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(log_prefix) * h


def chi_square_survival(statistic, df):
    """Upper-tail probability of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return _gamma_q(df / 2.0, statistic / 2.0)


def chi_square_test(observed, headcount):
    """Chi-square goodness-of-fit test of winner counts against headcount proportions.

    observed: dict department -> number of winners
    headcount: dict department -> headcount
    Returns a dict with keys statistic, df, p_value, expected, or None when the
    test cannot be computed.
    """
    total_headcount = sum(headcount.values())
    total_observed = sum(observed.get(dept, 0) for dept in headcount)
    if len(headcount) < 2 or total_observed == 0 or total_headcount == 0:
        return None
    chi2 = 0.0
    expected = {}
    for dept, count in headcount.items():
        exp = total_observed * count / total_headcount
        obs = observed.get(dept, 0)
        expected[dept] = exp
        chi2 += (obs - exp) ** 2 / exp
    df = len(headcount) - 1
    return {
        "statistic": chi2,
        "df": df,
        "p_value": chi_square_survival(chi2, df),
        "expected": expected,
    }
