"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize draws without user input.

    Algorithm: A-Res (Efraimidis & Spirakis) weighted sampling without replacement.
    For each candidate i with normalised weight w_i, a key u_i ** (1 / w_i) is
    computed with u_i uniform in (0, 1]; the items with the largest keys win.
    The logarithm log(u_i) / w_i is used internally (same ordering, no underflow).

    Repeat policy per prize (allow_duplicate):
      - False: employees who already won any earlier prize are removed from the pool.
      - True:  earlier winners remain eligible for this prize.
      Within a single prize an employee can win at most once.
    """

    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.algorithm = "A-Res"
        self.started_at = None
        self.status = "idle"

    # ---------------------------------------------------------------- public
    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule
                ("equal" | "score" | "tenure"), allow_duplicate (bool).
        Returns dict: prize name -> list of winning employee dicts.
        If a prize cannot be filled, its list is empty and a prompt is printed.
        """
        self._validate(employees, prizes)
        self.started_at = datetime.now()
        self.status = "running"

        results = {}
        winner_indices = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            if prize["allow_duplicate"]:
                pool = list(range(len(employees)))
            else:
                pool = [i for i in range(len(employees)) if i not in winner_indices]

            chosen = self._weighted_sample(employees, pool, prize)
            if chosen is None:
                print(
                    f"Not enough eligible candidates for {name}: "
                    f"the draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = [employees[i] for i in chosen]
            winner_indices.update(chosen)

        self.status = "completed"
        return results

    # --------------------------------------------------------------- helpers
    def _raw_weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, employees, pool, prize):
        """A-Res sampling of `quantity` items from `pool`. Returns indices or None."""
        rule = prize["weight_rule"]
        quantity = prize["quantity"]

        raw = {i: self._raw_weight(employees[i], rule) for i in pool}
        eligible = [i for i in pool if raw[i] > 0]
        total_metric = sum(raw[i] for i in eligible)
        if len(eligible) < quantity or total_metric <= 0:
            return None

        # Individual weight = individual metric value / total metric value.
        normalized = {i: raw[i] / total_metric for i in eligible}

        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        notice.daemon = True
        notice.start()
        try:
            keyed = []
            for i in eligible:
                u = 1.0 - self._rng.random()  # uniform in (0, 1]
                key = math.log(u) / normalized[i]  # log of u ** (1 / w)
                keyed.append((key, i))
        finally:
            notice.cancel()

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [i for _, i in keyed[:quantity]]

    def _validate(self, employees, prizes):
        if not employees:
            raise ValueError("employee list is empty")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"employee record missing key '{key}'")
        if not prizes:
            raise ValueError("no prizes configured")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"prize record missing key '{key}'")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name '{prize['name']}'")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"prize '{prize['name']}' quantity must be a positive integer")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"prize '{prize['name']}' has invalid weight rule")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"prize '{prize['name']}' allow_duplicate must be a bool")
