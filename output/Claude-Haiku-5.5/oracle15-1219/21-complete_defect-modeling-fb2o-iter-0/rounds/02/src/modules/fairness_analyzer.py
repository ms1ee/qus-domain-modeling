"""Fairness statistics: Z-test on winners' points, chi-squared test on
department winner distribution, and an automatic randomness verdict."""

import math

from modules.employee_manager import get_department_code

SIGNIFICANCE_LEVEL = 0.05


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
    total = 1.0 / a
    term = 1.0 / a
    ap = a
    for _ in range(1000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi_square_survival(statistic, df):
    """P(X >= statistic) for a chi-squared distribution with df degrees of freedom."""
    if df < 1:
        return 1.0
    if statistic <= 0:
        return 1.0
    a = df / 2.0
    x = statistic / 2.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


class FairnessAnalyzer:
    def analyze(self, results, employees):
        """
        Compute fairness statistics.

        Returns a dict with keys: total_employees, winner_count, winner_mean,
        overall_mean, std_dev, z_score, p_value, significant, note,
        department_ratios (list of dicts with code, headcount,
        department_proportion, winner_count, winner_ratio),
        chi_square, chi_square_df, chi_square_p_value,
        z_test_passed, chi_square_passed, randomness_score, randomness_verdict.
        """
        winners = [winner for winners_list in results.values() for winner in winners_list]

        total = len(employees)
        scores = [e["score"] for e in employees]
        overall_mean = sum(scores) / total if total else 0.0
        variance = sum((s - overall_mean) ** 2 for s in scores) / total if total else 0.0
        std_dev = math.sqrt(variance)

        n = len(winners)
        winner_mean = sum(w["score"] for w in winners) / n if n else 0.0

        note = ""
        if n == 0:
            z_score, p_value = 0.0, 1.0
            note = "No winners were drawn; the Z-test cannot be performed."
        elif std_dev == 0:
            z_score, p_value = 0.0, 1.0
            note = "All employees have identical points; the Z-test is not meaningful."
        else:
            standard_error = std_dev / math.sqrt(n)
            z_score = (winner_mean - overall_mean) / standard_error
            p_value = math.erfc(abs(z_score) / math.sqrt(2))  # two-sided

        significant = n > 0 and std_dev > 0 and p_value < SIGNIFICANCE_LEVEL

        dept_headcount = {}
        for employee in employees:
            code = get_department_code(employee["employee_id"])
            dept_headcount[code] = dept_headcount.get(code, 0) + 1

        dept_winners = {}
        for winner in winners:
            code = get_department_code(winner["employee_id"])
            dept_winners[code] = dept_winners.get(code, 0) + 1

        department_ratios = []
        for code in sorted(dept_headcount):
            headcount = dept_headcount[code]
            winner_count = dept_winners.get(code, 0)
            department_ratios.append({
                "code": code,
                "headcount": headcount,
                "department_proportion": headcount / total if total else 0.0,
                "winner_count": winner_count,
                "winner_ratio": winner_count / n if n else 0.0,
            })

        # Chi-squared goodness-of-fit: observed department winners vs expected
        # (winner count * department proportion).
        chi_square = 0.0
        for item in department_ratios:
            expected = n * item["department_proportion"]
            if expected > 0:
                chi_square += (item["winner_count"] - expected) ** 2 / expected
        chi_df = len(department_ratios) - 1
        if n == 0 or chi_df < 1:
            chi_p_value = 1.0
        else:
            chi_p_value = chi_square_survival(chi_square, chi_df)

        # Automatic randomness marking: both tests must pass at alpha = 0.05.
        if n == 0:
            z_passed = False
            chi_passed = False
            score = 0
            verdict = "N/A (no winners)"
        else:
            z_passed = True if std_dev == 0 else p_value >= SIGNIFICANCE_LEVEL
            chi_passed = chi_p_value >= SIGNIFICANCE_LEVEL
            score = int(z_passed) + int(chi_passed)
            verdict = "PASS" if score == 2 else "FAIL"

        return {
            "total_employees": total,
            "winner_count": n,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "std_dev": std_dev,
            "z_score": z_score,
            "p_value": p_value,
            "significant": significant,
            "note": note,
            "department_ratios": department_ratios,
            "chi_square": chi_square,
            "chi_square_df": chi_df if chi_df > 0 else 0,
            "chi_square_p_value": chi_p_value,
            "z_test_passed": z_passed,
            "chi_square_passed": chi_passed,
            "randomness_score": score,
            "randomness_verdict": verdict,
        }
