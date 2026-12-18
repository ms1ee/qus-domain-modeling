"""Weighted random sampling lottery engine (A-Res algorithm)."""

import math
import random
import threading

WAIT_THRESHOLD_SECONDS = 3.0
WEIGHT_RULES = ("equal", "score", "tenure")
MIN_WEIGHT = 1e-12


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            pool = [e for e in employees if e["employee_id"] not in excluded_ids]
            if len(pool) < quantity:
                print(f"Warning: not enough candidates for '{name}' "
                      f"(needed {quantity}, available {len(pool)}). "
                      f"The draw for this prize is terminated.", flush=True)
                results[name] = []
                continue

            winners = self._draw_one_prize(pool, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    @staticmethod
    def _validate_prize(prize):
        if prize["weight_rule"] not in WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")
        if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
            raise ValueError("Prize quantity must be a positive integer.")

    def _draw_one_prize(self, pool, prize):
        finished = threading.Event()

        def notify_slow():
            if not finished.is_set():
                print("Drawing, please wait...", flush=True)

        timer = threading.Timer(WAIT_THRESHOLD_SECONDS, notify_slow)
        timer.daemon = True
        timer.start()
        try:
            weights = [self._weight(employee, prize["weight_rule"]) for employee in pool]
            return self._a_res_sample(pool, weights, prize["quantity"])
        finally:
            finished.set()
            timer.cancel()

    @staticmethod
    def _weight(employee, rule):
        """Raw weight. Normalisation (value / total) does not change A-Res ordering."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(float(employee["score"]), 0.0)
        return max(float(employee["tenure"]), 0.0)

    @staticmethod
    def _a_res_sample(pool, weights, quantity):
        """Algorithm A-Res: key_i = u_i^(1/w_i), keep the k largest keys.

        Computed in log space as log(u_i) / w_i for numerical stability.
        Zero-weight candidates receive a tiny positive weight so they remain
        eligible only with negligible probability.
        """
        keyed = []
        for index, weight in enumerate(weights):
            w = weight if weight > 0.0 else MIN_WEIGHT
            u = 1.0 - random.random()  # in (0, 1]
            keyed.append((math.log(u) / w, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [pool[index] for _, index in keyed[:quantity]]
