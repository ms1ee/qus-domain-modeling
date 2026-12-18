"""Statistical tests used by the fairness report."""

import math


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))

    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


class FairnessAnalyzer:
    """Provides Z-test and chi-square test helpers."""

    ALPHA = 0.05

    @staticmethod
    def z_test(sample, population):
        """Two-sided Z-test of the sample mean against the population mean.

        Returns (z, p_value). Uses the population standard deviation (sample form, n-1).
        """
        n = len(sample)
        big_n = len(population)
        if n == 0 or big_n < 2:
            return 0.0, 1.0

        pop_mean = sum(population) / big_n
        variance = sum((x - pop_mean) ** 2 for x in population) / (big_n - 1)
        sigma = math.sqrt(variance)
        if sigma == 0:
            return 0.0, 1.0

        sample_mean = sum(sample) / n
        z = (sample_mean - pop_mean) / (sigma / math.sqrt(n))
        p_value = math.erfc(abs(z) / math.sqrt(2.0))
        return z, p_value

    @staticmethod
    def chi_square(observed, population):
        """Chi-square goodness-of-fit test.

        observed: dict department -> number of winner records.
        population: dict department -> headcount.
        Returns (chi2, degrees_of_freedom, p_value).
        """
        total_observed = sum(observed.get(dept, 0) for dept in population)
        total_population = sum(population.values())
        if total_population == 0 or total_observed == 0:
            return 0.0, max(len(population) - 1, 0), 1.0

        chi2 = 0.0
        for dept, headcount in population.items():
            expected = total_observed * headcount / total_population
            if expected <= 0:
                continue
            diff = observed.get(dept, 0) - expected
            chi2 += diff * diff / expected

        df = len(population) - 1
        if df < 1:
            return 0.0, 0, 1.0
        p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
        return chi2, df, p_value

    @classmethod
    def verdict(cls, p_value):
        if p_value > cls.ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"
