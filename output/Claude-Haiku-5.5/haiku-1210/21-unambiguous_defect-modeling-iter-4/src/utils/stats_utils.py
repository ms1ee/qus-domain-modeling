"""Standard-library statistical tests (t-test and chi-square goodness-of-fit)."""

import math


_EPS = 3.0e-14
_FPMIN = 1.0e-300
_MAX_ITER = 300


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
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
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return h


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    front = math.exp(ln_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("Shape parameter must be positive.")
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITER * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, 1.0 - p)

    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER * 10):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def one_sample_t_test(sample: list[float], population_mean: float) -> tuple[float, int, float]:
    """Two-sided one-sample t-test. Returns (t statistic, degrees of freedom, p-value)."""
    n = len(sample)
    if n < 2:
        raise ValueError("At least two observations are required.")
    mean = sum(sample) / n
    variance = sum((x - mean) ** 2 for x in sample) / (n - 1)
    df = n - 1
    if variance == 0.0:
        if mean == population_mean:
            return 0.0, df, 1.0
        t_stat = math.inf if mean > population_mean else -math.inf
    else:
        t_stat = (mean - population_mean) / math.sqrt(variance / n)
    # Two-sided p-value: I_{df/(df+t^2)}(df/2, 1/2)
    x = df / (df + t_stat * t_stat) if math.isfinite(t_stat) else 0.0
    p_value = regularized_incomplete_beta(x, df / 2.0, 0.5)
    return t_stat, df, min(1.0, max(0.0, p_value))


def chi_square_goodness_of_fit(observed: list[float], expected: list[float]) -> tuple[float, int, float]:
    """Chi-square goodness-of-fit test. Returns (chi2 statistic, df, p-value)."""
    if len(observed) != len(expected):
        raise ValueError("Observed and expected lengths differ.")
    k = len(observed)
    df = k - 1
    if df <= 0:
        raise ValueError("At least two categories are required.")
    stat = 0.0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        stat += (obs - exp) ** 2 / exp
    p_value = regularized_gamma_q(df / 2.0, stat / 2.0)
    return stat, df, min(1.0, max(0.0, p_value))
