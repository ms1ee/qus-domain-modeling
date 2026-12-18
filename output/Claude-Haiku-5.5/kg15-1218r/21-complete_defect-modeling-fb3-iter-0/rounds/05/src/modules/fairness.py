"""Fairness analysis: Z-test on winners' points and chi-squared test on department winners."""

import math


def compute_fairness(employees, results):
    """Compute the fairness statistics of a lottery draw.

    employees: full employee list (dicts with "score", "employee_id", ...).
    results: dict prize name -> list of winners.
    Returns a dict with overall and winner statistics, the Z-score and two-sided
    p-value for the winners' mean points, the chi-squared statistic and p-value for
    department winner counts, and per-department winner ratios.
    """
    if not employees:
        raise ValueError("Employee list is empty.")

    scores_all = [float(e["score"]) for e in employees]
    total = len(scores_all)
    overall_mean = sum(scores_all) / total
    variance = sum((s - overall_mean) ** 2 for s in scores_all) / total
    overall_std = math.sqrt(variance)

    winners = _unique_winners(results or {})
    n = len(winners)

    winners_mean = None
    z_score = None
    p_value = None
    if n > 0:
        winners_mean = sum(float(w["score"]) for w in winners) / n
        if overall_std == 0:
            if abs(winners_mean - overall_mean) < 1e-12:
                z_score = 0.0
                p_value = 1.0
        else:
            standard_error = overall_std / math.sqrt(n)
            z_score = (winners_mean - overall_mean) / standard_error
            p_value = math.erfc(abs(z_score) / math.sqrt(2))

    headcounts = {}
    for employee in employees:
        code = employee["employee_id"][:2]
        headcounts[code] = headcounts.get(code, 0) + 1

    winner_counts = {}
    for winner in winners:
        code = winner["employee_id"][:2]
        winner_counts[code] = winner_counts.get(code, 0) + 1

    department_rows = []
    for code in sorted(headcounts):
        headcount = headcounts[code]
        proportion = headcount / total
        winner_count = winner_counts.get(code, 0)
        winner_ratio = winner_count / n if n else 0.0
        department_rows.append({
            "code": code,
            "headcount": headcount,
            "proportion": proportion,
            "winners": winner_count,
            "winner_ratio": winner_ratio,
            "difference": winner_ratio - proportion,
            "expected": n * proportion,
        })

    chi_square, chi_p_value, chi_df = _chi_squared_test(department_rows, n)

    return {
        "population_size": total,
        "overall_mean": overall_mean,
        "overall_std": overall_std,
        "unique_winners": n,
        "winners_mean": winners_mean,
        "z_score": z_score,
        "p_value": p_value,
        "chi_square": chi_square,
        "chi_square_p_value": chi_p_value,
        "chi_square_df": chi_df,
        "departments": department_rows,
    }


def _chi_squared_test(department_rows, n):
    """Goodness-of-fit test: observed department winner counts vs expected (n * proportion)."""
    categories = [row for row in department_rows if row["expected"] > 0]
    df = len(categories) - 1
    if n == 0 or df < 1:
        return None, None, df
    chi_square = sum(
        (row["winners"] - row["expected"]) ** 2 / row["expected"] for row in categories
    )
    p_value = chi_square_survival(chi_square, df)
    return chi_square, p_value, df


def chi_square_survival(x, df):
    """P(X >= x) for a chi-squared distribution with df degrees of freedom."""
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("invalid arguments for regularized_gamma_q")
    if x == 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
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
        if abs(delta - 1.0) < 1e-15:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def _unique_winners(results):
    seen = set()
    ordered = []
    for winners in results.values():
        for winner in winners:
            if winner["employee_id"] not in seen:
                seen.add(winner["employee_id"])
                ordered.append(winner)
    return ordered
