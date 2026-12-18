"""Statistical helpers for the fairness report (Z-test and chi-square test)."""

import math
from collections import Counter

SIGNIFICANCE_LEVEL = 0.05


def normal_two_sided_p_value(z):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_series(a, x):
    """Lower regularized incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    """Upper regularized incomplete gamma Q(a, x) via continued fraction (Lentz)."""
    fpmin = 1e-300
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_upper_gamma(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of the chi-square distribution."""
    if df < 1 or chi2 <= 0:
        return 1.0
    p_value = regularized_upper_gamma(df / 2.0, chi2 / 2.0)
    return min(1.0, max(0.0, p_value))


class FairnessAnalyzer:
    """Performs the statistical tests used by the fairness report."""

    def z_test(self, winner_values, population_values):
        """Z-test comparing the winners' mean with the population mean.

        Returns (z statistic, two-sided p-value).
        """
        n = len(winner_values)
        population_size = len(population_values)
        if n == 0 or population_size == 0:
            return 0.0, 1.0
        population_mean = sum(population_values) / population_size
        variance = sum((v - population_mean) ** 2 for v in population_values) / population_size
        sigma = math.sqrt(variance)
        if sigma == 0:
            return 0.0, 1.0
        winner_mean = sum(winner_values) / n
        z = (winner_mean - population_mean) / (sigma / math.sqrt(n))
        return z, normal_two_sided_p_value(z)

    def chi_square_test(self, winner_groups, population_groups):
        """Chi-square goodness-of-fit test of winner group ratios against population ratios.

        Returns (chi-square value, p-value, degrees of freedom).
        """
        population_size = len(population_groups)
        winner_count = len(winner_groups)
        if population_size == 0 or winner_count == 0:
            return 0.0, 1.0, 0
        population_counts = Counter(population_groups)
        winner_counts = Counter(winner_groups)
        chi2 = 0.0
        for group, pop_count in population_counts.items():
            expected = winner_count * pop_count / population_size
            observed = winner_counts.get(group, 0)
            chi2 += (observed - expected) ** 2 / expected
        df = len(population_counts) - 1
        return chi2, chi_square_p_value(chi2, df), df
