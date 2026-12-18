"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import sys
import threading


class LotteryEngine:
    """Executes multi-prize lottery draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULE_ALIASES = {
        "equal": "equal",
        "uniform": "equal",
        "score": "score",
        "points": "score",
        "tenure": "tenure",
    }

    def __init__(self, rng=None):
        # rng: optional object with a random() method. If omitted, the standard
        # module-level random functions are used at draw time.
        self._rng = rng
        self._last_results = {}

    def get_last_results(self):
        return {name: list(winners) for name, winners in self._last_results.items()}

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name to the list of winner employee dicts.
        """
        employees = list(employees or [])
        pool = [self._normalize_employee(e) for e in employees]
        normalized_prizes = self._normalize_prizes(prizes)

        results = {}
        won_indices = set()
        total_prizes = len(normalized_prizes)

        for position, prize in enumerate(normalized_prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            if prize["allow_duplicate"]:
                candidates = list(range(len(pool)))
            else:
                candidates = [i for i in range(len(pool)) if i not in won_indices]

            if len(candidates) < quantity:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(required {quantity}, available {len(candidates)}). "
                    f"The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            selected = self._draw_with_timer(pool, candidates, prize["weight_rule"], quantity)
            won_indices.update(selected)
            results[name] = [employees[i] for i in selected]
            print(f"{name} draw completed: {len(selected)} winner(s) selected.")

        self._last_results = results
        return results

    # ----- input normalization -------------------------------------------------

    @staticmethod
    def _normalize_employee(employee):
        score = employee.get("score", employee.get("participation_points", 0))
        tenure = employee.get("tenure", employee.get("length_of_employment", 0))
        return {
            "score": float(score) if score is not None else 0.0,
            "tenure": float(tenure) if tenure is not None else 0.0,
        }

    def _normalize_prizes(self, prizes):
        normalized = []
        names = set()
        for prize in prizes or []:
            name = str(prize.get("name", ""))
            if not name:
                raise ValueError("prize name is required")
            if name in names:
                raise ValueError(f"prize name must be unique: {name}")
            names.add(name)

            quantity = int(prize.get("quantity", 0))
            if quantity <= 0:
                raise ValueError(f"quantity must be a positive integer: {name}")

            raw_rule = str(prize.get("weight_rule", "equal")).strip().lower()
            if raw_rule not in self.WEIGHT_RULE_ALIASES:
                raise ValueError(f"invalid weight rule for prize: {name}")

            normalized.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": self.WEIGHT_RULE_ALIASES[raw_rule],
                "allow_duplicate": bool(prize.get("allow_duplicate", False)),
            })
        return normalized

    # ----- sampling ------------------------------------------------------------

    def _random(self):
        """Uniform random float in [0, 1)."""
        if self._rng is not None:
            return self._rng.random()
        return random.random()

    def _draw_with_timer(self, pool, candidates, rule, quantity):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(pool, candidates, rule, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...")

    def _weighted_sample(self, pool, candidates, rule, quantity):
        """A-Res weighted sampling without replacement.

        For each candidate i with weight w_i, draw u_i uniformly in (0, 1] and
        compute key_i = u_i^(1/w_i). The quantity candidates with the largest keys
        are selected. Keys are compared in log form, ln(u_i) / w_i, which gives the
        same ordering without numeric underflow.
        """
        weights = self._compute_weights([pool[i] for i in candidates], rule)
        keyed = []
        for index, weight in zip(candidates, weights):
            u = self._random()
            if u <= 0.0:
                u = sys.float_info.min
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    def _compute_weights(self, pool, rule):
        """Normalized weights: individual metric value / total metric value.

        equal: metric = 1
        score: metric = 1 / participation points (inversely proportional);
               points below 1 are treated as 1 to avoid division by zero.
        tenure: metric = length of employment in months.
        """
        count = len(pool)
        if count == 0:
            return []
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            raw = [1.0 / max(employee["score"], 1.0) for employee in pool]
        elif rule == "tenure":
            raw = [max(employee["tenure"], 0.0) for employee in pool]
        else:
            raise ValueError(f"unknown weight rule: {rule}")

        total = sum(raw)
        if total <= 0:
            return [1.0 / count] * count
        return [value / total for value in raw]
