"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import time


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        pass

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict mapping prize name -> list of winning employee dicts.

        Repeat-win rules:
        - A prize with allow_duplicate=False excludes every employee who has already won
          any prize, and its winners are removed from the pool for all subsequent prizes.
        - A prize with allow_duplicate=True excludes only employees whose earlier wins
          came from a prize that disallowed repeats (those winners were removed).
        """
        self._validate_prizes(prizes)
        results = {}
        total = len(prizes)
        blocked_ids = set()  # winners of prizes that disallow repeats (removed for good)
        all_won_ids = set()  # everyone who has won any prize so far

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                pool = [emp for emp in employees if id(emp) not in blocked_ids]
            else:
                pool = [emp for emp in employees if id(emp) not in all_won_ids]

            selected = self._timed_draw(pool, prize)
            if selected is None:
                print(
                    f"Warning: not enough eligible candidates for '{name}'. "
                    "The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = selected
            for emp in selected:
                all_won_ids.add(id(emp))
                if not prize["allow_duplicate"]:
                    blocked_ids.add(id(emp))

        return results

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _validate_prizes(self, prizes):
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity for '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate for '{name}' must be a boolean.")

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _timed_draw(self, pool, prize):
        """Run one draw and report a wait message if it exceeds the threshold."""
        start = time.perf_counter()
        selected = self._weighted_sample(pool, prize["quantity"], prize["weight_rule"])
        elapsed = time.perf_counter() - start
        if elapsed > self.WAIT_THRESHOLD_SECONDS:
            print("Drawing, please wait...")
        return selected

    def _metric(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, pool, quantity, rule):
        """A-Res weighted sampling without replacement (Efraimidis-Spirakis).

        Normalized weight of each eligible candidate: w_i = m_i / sum(m_j), where m_j is
        the metric (1 for uniform, points, or tenure) over candidates with m_j > 0.
        For each eligible candidate in pool order: u_i = random.random(), key = u_i ** (1 / w_i),
        computed in log form as log(u_i) / w_i. The `quantity` candidates with the largest
        keys are selected. Candidates with non-positive metric are excluded.
        Returns None when there are not enough eligible candidates.
        """
        eligible = []
        for emp in pool:
            metric = self._metric(emp, rule)
            if metric > 0:
                eligible.append((emp, metric))

        if len(eligible) < quantity:
            return None

        total_metric = sum(metric for _, metric in eligible)
        keyed = []
        for emp, metric in eligible:
            weight = metric / total_metric
            u = random.random()
            if u <= 0.0:
                u = 5e-324  # smallest positive float, avoids log(0)
            key = math.log(u) / weight
            keyed.append((key, emp))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]
