"""Statistical fairness analysis.

- Z-test: winners' mean participation points vs. the overall mean
  (population standard deviation taken from the full employee list, large-sample normal approximation).
- Chi-squared goodness-of-fit test: department winner counts vs. department headcount proportions.
  Departments whose expected winner count is below 5 are pooled into one "Other" category so the
  chi-squared approximation stays valid; the test is used for the marking if the pooled expected counts are >= 5.

Two tests are combined, so the significance level is Bonferroni-corrected: alpha / (number of tests used).
Only the standard library is used.
"""

import math
from datetime import datetime

ALPHA = 0.05
_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 300
MIN_EXPECTED_COUNT = 5.0
OTHER_CODE = "Other"


# ---------------------------------------------------------------------- special functions
def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def normal_two_sided_p(z_value):
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def chi_squared_survival(statistic, df):
    return regularized_gamma_q(df / 2.0, statistic / 2.0)


# ---------------------------------------------------------------------- analyzer
class FairnessAnalyzer:
    """Computes the fairness analysis for a completed draw."""

    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    @staticmethod
    def _mean(values):
        return sum(values) / len(values)

    def analyze(self, employees, results):
        notes = []
        analysis = {
            "generated_at": datetime.now(),
            "overall_mean": 0.0,
            "overall_std": 0.0,
            "winner_count": 0,
            "winner_mean": None,
            "z_test": None,
            "department_rows": [],
            "chi_test": None,
            "notes": notes,
            "verdict": "",
            "marking": "FAIL",
            "reasonable": False,
        }
        if employees:
            scores = [e["score"] for e in employees]
            analysis["overall_mean"] = self._mean(scores)
            mu = analysis["overall_mean"]
            analysis["overall_std"] = math.sqrt(sum((x - mu) ** 2 for x in scores) / len(scores))

        winners = [winner for winners_list in results.values() for winner in winners_list]
        analysis["winner_count"] = len(winners)
        if not winners:
            analysis["verdict"] = "NO DATA - no winners to analyze"
            analysis["marking"] = "N/A"
            return analysis

        winner_scores = [winner["score"] for winner in winners]
        analysis["winner_mean"] = self._mean(winner_scores)
        analysis["z_test"] = self._z_test(
            winner_scores, analysis["overall_mean"], analysis["overall_std"], notes)
        analysis["department_rows"] = self._department_rows(employees, winners)
        analysis["chi_test"] = self._chi_squared(analysis["department_rows"], len(winners), notes)
        analysis["verdict"], analysis["reasonable"] = self._verdict(
            analysis["z_test"], analysis["chi_test"], notes)
        if analysis["reasonable"]:
            analysis["marking"] = "PASS"
        elif analysis["verdict"].startswith("INCONCLUSIVE"):
            analysis["marking"] = "INCONCLUSIVE"
        else:
            analysis["marking"] = "FAIL"
        return analysis

    def _z_test(self, sample, mu, sigma, notes):
        n = len(sample)
        if n < 1:
            notes.append("Z-test not performed: no winners.")
            return None
        if sigma <= 0.0:
            notes.append("Z-test not performed: employees' participation points have zero variance.")
            return None
        mean_value = self._mean(sample)
        z_value = (mean_value - mu) / (sigma / math.sqrt(n))
        if n < 30:
            notes.append("Fewer than 30 winners: the normal approximation of the Z-test is rough.")
        return {
            "testName": "Z-test (winners' mean participation points vs. overall mean)",
            "statistic": z_value,
            "pValue": normal_two_sided_p(z_value),
            "significanceLevel": ALPHA,
            "degreesOfFreedom": None,
        }

    def _department_rows(self, employees, winners):
        total_employees = len(employees)
        headcount = {}
        for employee in employees:
            code = self.department_code(employee["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1
        win_counts = {}
        for winner in winners:
            code = self.department_code(winner["employee_id"])
            win_counts[code] = win_counts.get(code, 0) + 1

        total_winners = len(winners)
        rows = []
        for code in sorted(headcount):
            count = headcount[code]
            wins = win_counts.get(code, 0)
            rows.append({
                "code": code,
                "headcount": count,
                "proportion": count / total_employees,
                "winners": wins,
                "winner_ratio": wins / total_winners,
                "expected": None,
            })
        return rows

    def _chi_squared(self, rows, total_winners, notes):
        if len(rows) < 2:
            notes.append("Chi-squared test not performed: only one department is present.")
            return None

        # Expected counts per department under the uniform-probability hypothesis.
        for row in rows:
            row["expected"] = total_winners * row["proportion"]

        # Pool sparse departments (expected < 5) into one "Other" category.
        groups = [(row["code"], row["winners"], row["expected"])
                  for row in rows if row["expected"] >= MIN_EXPECTED_COUNT]
        sparse = [row for row in rows if row["expected"] < MIN_EXPECTED_COUNT]
        if sparse:
            other_obs = sum(row["winners"] for row in sparse)
            other_exp = sum(row["expected"] for row in sparse)
            groups.append((OTHER_CODE, other_obs, other_exp))
            notes.append("Departments with expected winner count below 5 were pooled into '{}' "
                         "for the chi-squared test.".format(OTHER_CODE))

        if len(groups) < 2:
            notes.append("Chi-squared test not performed: too few categories after pooling.")
            return None

        statistic = sum((obs - exp) ** 2 / exp for _, obs, exp in groups)
        valid = all(exp >= MIN_EXPECTED_COUNT for _, _, exp in groups)
        if not valid:
            notes.append("Pooled expected counts are still below 5; the chi-squared approximation is "
                         "unreliable and is shown for information only (not used for the marking).")
        df = len(groups) - 1
        return {
            "testName": "Chi-squared test (department winner counts vs. headcount proportions)",
            "statistic": statistic,
            "pValue": chi_squared_survival(statistic, df),
            "significanceLevel": ALPHA,
            "degreesOfFreedom": df,
            "valid": valid,
        }

    @staticmethod
    def _verdict(z_test, chi_test, notes):
        p_values = []
        if z_test is not None:
            p_values.append(z_test["pValue"])
        if chi_test is not None and chi_test.get("valid", True):
            p_values.append(chi_test["pValue"])
        if not p_values:
            return "INCONCLUSIVE - not enough data for statistical tests", False
        adjusted_alpha = ALPHA / len(p_values)
        notes.append("Significance level per test (Bonferroni-corrected, {} test(s)): {:.4f}."
                     .format(len(p_values), adjusted_alpha))
        if all(p >= adjusted_alpha for p in p_values):
            return "PASS - results look reasonable (no significant deviation detected)", True
        return "FAIL - results do not look reasonable (significant deviation detected); review recommended", False
