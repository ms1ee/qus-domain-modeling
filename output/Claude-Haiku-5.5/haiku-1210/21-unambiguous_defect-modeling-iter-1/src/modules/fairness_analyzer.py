"""Fairness analysis: t-test on winners' points and chi-square test on department ratios."""

from utils.stats_utils import chi_square_goodness_of_fit, one_sample_t_test


class FairnessAnalyzer:
    """Compares the winners against the overall population."""

    ALPHA = 0.05

    def analyze(self, employees, results):
        if not employees:
            raise ValueError("员工名单为空，无法进行公平性分析。")
        winners = [w for group in (results or {}).values() for w in group]
        population_size = len(employees)
        overall_mean = sum(e["score"] for e in employees) / population_size

        tests = []
        notes = []
        winner_mean = None
        if winners:
            winner_mean = sum(w["score"] for w in winners) / len(winners)

        # 1) Mean participation points of winners vs overall mean (one-sample t-test).
        if len(winners) >= 2:
            t_stat, p_value = one_sample_t_test([w["score"] for w in winners], overall_mean)
            tests.append({
                "test_name": "One-sample t-test (winners' participation points vs overall mean)",
                "statistic": t_stat,
                "p_value": p_value,
            })
        else:
            notes.append("Too few winners for the t-test (at least 2 required).")

        # 2) Department winner ratio vs department proportion (chi-square goodness-of-fit).
        dept_total = {}
        for e in employees:
            dept_total[e["department"]] = dept_total.get(e["department"], 0) + 1
        dept_wins = {}
        for w in winners:
            dept_wins[w["department"]] = dept_wins.get(w["department"], 0) + 1

        rows = []
        for code in sorted(dept_total):
            headcount = dept_total[code]
            proportion = headcount / population_size
            win_count = dept_wins.get(code, 0)
            ratio = win_count / len(winners) if winners else 0.0
            rows.append({
                "code": code,
                "headcount": headcount,
                "proportion": proportion,
                "winners": win_count,
                "winner_ratio": ratio,
            })

        if winners and len(dept_total) >= 2:
            observed = [r["winners"] for r in rows]
            expected = [len(winners) * r["proportion"] for r in rows]
            chi_stat, chi_p = chi_square_goodness_of_fit(observed, expected)
            tests.append({
                "test_name": "Chi-square goodness-of-fit (department winners vs headcount proportion)",
                "statistic": chi_stat,
                "p_value": chi_p,
            })
            if min(expected) < 5:
                notes.append("Some expected counts are below 5; the chi-square approximation may be less accurate.")
        elif not winners:
            notes.append("No winners; the department test was skipped.")
        else:
            notes.append("Only one department present; the department test was skipped.")

        if not tests:
            is_reasonable = None
            conclusion = "Insufficient data to evaluate fairness."
        else:
            significant = [t["test_name"] for t in tests if t["p_value"] < self.ALPHA]
            if not significant:
                is_reasonable = True
                conclusion = ("The results look reasonable: no statistically significant deviation "
                              "was detected (alpha = 0.05).")
            else:
                is_reasonable = False
                conclusion = ("Statistically significant deviation detected in: "
                              + "; ".join(significant) + ". Further review is recommended.")

        return {
            "population_size": population_size,
            "overall_mean": overall_mean,
            "winner_count": len(winners),
            "winner_mean": winner_mean,
            "tests": tests,
            "department_rows": rows,
            "notes": notes,
            "is_reasonable": is_reasonable,
            "conclusion": conclusion,
        }
