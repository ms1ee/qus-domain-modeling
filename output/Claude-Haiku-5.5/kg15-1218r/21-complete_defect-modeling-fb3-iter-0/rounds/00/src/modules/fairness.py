"""Fairness analysis: Z-test on winners' points and department winner ratios."""

import math


def compute_fairness(employees, results):
    """Compute the fairness statistics of a lottery draw.

    employees: full employee list (dicts with "score", "employee_id", ...).
    results: dict prize name -> list of winners.
    Returns a dict with overall and winner statistics, the Z-score, the two-sided
    p-value and per-department winner ratios.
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
        })

    return {
        "population_size": total,
        "overall_mean": overall_mean,
        "overall_std": overall_std,
        "unique_winners": n,
        "winners_mean": winners_mean,
        "z_score": z_score,
        "p_value": p_value,
        "departments": department_rows,
    }


def _unique_winners(results):
    seen = set()
    ordered = []
    for winners in results.values():
        for winner in winners:
            if winner["employee_id"] not in seen:
                seen.add(winner["employee_id"])
                ordered.append(winner)
    return ordered
