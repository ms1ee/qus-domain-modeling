"""Statistical helpers: Z-test, chi-square test and fairness computation."""

import math


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def sample_std(values):
    """Sample standard deviation (n-1 denominator); 0.0 if fewer than 2 values."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def department_of(employee):
    """Department code is the first 2 characters of the employee ID."""
    return str(employee["employee_id"])[:2]


def z_test_mean(sample, population):
    """Two-sided Z-test of the sample mean against the population mean.

    The population standard deviation is estimated from the whole population.
    Returns (z, p_value).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    sigma = sample_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mean(population)) / (sigma / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2))
    return z, min(max(p, 0.0), 1.0)


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return min(max(1.0 - p, 0.0), 1.0)
    # Continued fraction for Q(a, x)
    tiny = 1e-300
    b = x + 1 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-14:
            break
    q = math.exp(log_prefix) * h
    return min(max(q, 0.0), 1.0)


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    observed, expected: dict mapping category -> count.
    Returns (chi2, df, p_value).
    """
    categories = list(expected.keys())
    chi2 = 0.0
    for cat in categories:
        e = expected[cat]
        o = observed.get(cat, 0)
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(categories) - 1
    if df < 1:
        return chi2, max(df, 0), 1.0
    p = _regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p


def compute_fairness(winners, employees):
    """Compute fairness statistics for a set of winners against all employees.

    winners: flat list of winner employee dicts (one entry per win).
    employees: full employee list.
    Returns a dict with score and department statistics.
    """
    winners = list(winners)
    employees = list(employees)
    scores = [e["score"] for e in employees]
    winner_scores = [w["score"] for w in winners]

    z, z_p = z_test_mean(winner_scores, scores)

    total = len(employees)
    dept_counts = {}
    for e in employees:
        dept = department_of(e)
        dept_counts[dept] = dept_counts.get(dept, 0) + 1
    winner_dept_counts = {dept: 0 for dept in dept_counts}
    for w in winners:
        dept = department_of(w)
        winner_dept_counts[dept] = winner_dept_counts.get(dept, 0) + 1

    n_winners = len(winners)
    expected = {}
    for dept, count in dept_counts.items():
        expected[dept] = n_winners * count / total if total else 0.0

    chi2, df, chi_p = chi_square_test(winner_dept_counts, expected)

    dept_rows = []
    for dept in sorted(dept_counts):
        dept_rows.append({
            "department": dept,
            "headcount": dept_counts[dept],
            "share": dept_counts[dept] / total if total else 0.0,
            "winners": winner_dept_counts.get(dept, 0),
            "expected": expected[dept],
        })

    return {
        "winner_count": n_winners,
        "overall_mean": mean(scores),
        "winner_mean": mean(winner_scores),
        "z": z,
        "z_p": z_p,
        "dept_rows": dept_rows,
        "chi2": chi2,
        "df": df,
        "chi_p": chi_p,
    }
