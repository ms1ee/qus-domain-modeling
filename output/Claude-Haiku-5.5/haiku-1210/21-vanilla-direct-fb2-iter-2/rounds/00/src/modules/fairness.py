"""Fairness analysis: Z-test on participation points and chi-square test on departments."""

import math
import statistics

from modules.employee_manager import get_department

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_MESSAGE = "Statistically consistent with randomness"
INCONSISTENT_MESSAGE = "Not statistically consistent with randomness (p <= 0.05)"
NOT_ENOUGH_MESSAGE = "Not enough data to run this test"


def z_test(sample_values, population_values):
    """Z-test of the sample mean against the population mean (two-sided)."""
    n = len(sample_values)
    population_size = len(population_values)
    if n == 0 or population_size < 2:
        return None

    population_mean = statistics.fmean(population_values)
    sample_mean = statistics.fmean(sample_values)
    sigma = statistics.pstdev(population_values)

    if sigma == 0:
        if sample_mean != population_mean:
            return None
        z_value = 0.0
    else:
        z_value = (sample_mean - population_mean) / (sigma / math.sqrt(n))

    p_value = math.erfc(abs(z_value) / math.sqrt(2))  # two-sided p-value
    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "z": z_value,
        "p_value": p_value,
        "n": n,
    }


def chi_square_test(observed, population_counts):
    """Chi-square goodness-of-fit test of winner departments vs. department shares."""
    total_observed = sum(observed.values())
    population_total = sum(population_counts.values())
    if total_observed == 0 or population_total == 0 or len(population_counts) < 2:
        return None

    chi2 = 0.0
    rows = []
    for department in sorted(population_counts):
        share = population_counts[department] / population_total
        expected = total_observed * share
        obs = observed.get(department, 0)
        chi2 += (obs - expected) ** 2 / expected
        rows.append({
            "department": department,
            "observed": obs,
            "expected": expected,
            "population_share": share,
            "winner_ratio": obs / total_observed,
        })

    degrees_of_freedom = len(population_counts) - 1
    p_value = chi_square_survival(chi2, degrees_of_freedom)
    return {
        "chi2": chi2,
        "df": degrees_of_freedom,
        "p_value": p_value,
        "rows": rows,
        "n": total_observed,
    }


def chi_square_survival(x_value, degrees_of_freedom):
    """P(X >= x) for a chi-square distribution with the given degrees of freedom."""
    if degrees_of_freedom <= 0:
        return 1.0
    if x_value <= 0:
        return 1.0
    return _regularized_gamma_upper(degrees_of_freedom / 2.0, x_value / 2.0)


def _regularized_gamma_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series expansion for the lower function P(a, x)
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        lower = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - lower))

    # Continued fraction (modified Lentz) for the upper function Q(a, x)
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


def analyze(results, employees):
    """Compute fairness statistics for the draw results against the full employee list."""
    winners = [winner for prize_winners in results.values() for winner in prize_winners]

    z_result = z_test(
        [float(winner["score"]) for winner in winners],
        [float(employee["score"]) for employee in employees],
    )

    observed = {}
    for winner in winners:
        department = get_department(winner["employee_id"])
        observed[department] = observed.get(department, 0) + 1

    population_counts = {}
    for employee in employees:
        department = get_department(employee["employee_id"])
        population_counts[department] = population_counts.get(department, 0) + 1

    chi_result = chi_square_test(observed, population_counts)

    return {
        "winner_count": len(winners),
        "employee_count": len(employees),
        "z_test": z_result,
        "chi_square": chi_result,
    }


def verdict(p_value):
    """Return the conclusion text for a p-value."""
    if p_value is None:
        return NOT_ENOUGH_MESSAGE
    if p_value > SIGNIFICANCE_LEVEL:
        return CONSISTENT_MESSAGE
    return INCONSISTENT_MESSAGE


def _format_p(p_value):
    if p_value < 0.0001:
        return "< 0.0001"
    return f"{p_value:.4f}"


def format_report_lines(analysis):
    """Format the fairness analysis as report text lines (English)."""
    lines = [
        "=== Fairness Report ===",
        f"Total winners: {analysis['winner_count']} (out of {analysis['employee_count']} employees)",
        "",
        "[1] Z-test: participation points of winners vs. overall mean",
    ]

    z_result = analysis["z_test"]
    if z_result is None:
        lines.append(f"  {NOT_ENOUGH_MESSAGE}")
    else:
        lines += [
            f"  Mean points of winners: {z_result['sample_mean']:.4f}",
            f"  Mean points of all employees: {z_result['population_mean']:.4f}",
            f"  Z statistic: {z_result['z']:.4f}",
            f"  p-value: {_format_p(z_result['p_value'])}",
            f"  Conclusion: {verdict(z_result['p_value'])}",
        ]

    lines += ["", "[2] Chi-square test: department distribution of winners vs. department proportions"]

    chi_result = analysis["chi_square"]
    if chi_result is None:
        lines.append(f"  {NOT_ENOUGH_MESSAGE}")
    else:
        lines.append("  Department | Winners | Winner ratio | Dept. share | Expected")
        for row in chi_result["rows"]:
            lines.append(
                f"  {row['department']:<10} | {row['observed']:>7} | "
                f"{row['winner_ratio']:>11.2%} | {row['population_share']:>11.2%} | "
                f"{row['expected']:>8.2f}"
            )
        lines += [
            f"  χ² value: {chi_result['chi2']:.4f}",
            f"  Degrees of freedom: {chi_result['df']}",
            f"  p-value: {_format_p(chi_result['p_value'])}",
            f"  Conclusion: {verdict(chi_result['p_value'])}",
        ]
    return lines
