"""Weighted random draw engine using the A-Res algorithm."""
import heapq
import math
import random
import threading


class LotteryEngine:
    """Executes prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # Default to the shared `random` module so that random.seed() makes
        # draws reproducible. An explicit generator may be injected instead.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns: dict mapping prize name -> list of winning employee dicts.

        Winners of a prize whose allow_duplicate is False are removed from the
        candidate pool for all subsequent prizes.
        """
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            allow_duplicate = prize["allow_duplicate"]

            print(f"Drawing {name} ({index}/{total})...")
            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            weights = [self._weight(e, rule) for e in candidates]
            eligible = sum(1 for w in weights if w > 0)

            if eligible < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"only {eligible} eligible. The draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._draw_with_progress(candidates, weights, quantity)
            results[name] = winners
            if not allow_duplicate:
                excluded_ids.update(w["employee_id"] for w in winners)
            print(f"{name}: {len(winners)} winner(s) drawn.")

        return results

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate_prizes(prizes):
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key '{key}'.")
            if prize["weight_rule"] not in LotteryEngine.VALID_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("Prize quantity must be a positive integer.")

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Invalid weight rule: {rule}")

    def a_res_sample(self, weights, k):
        """A-Res weighted sampling without replacement.

        Each item i gets key = u_i ** (1 / w_i) with u_i ~ U(0, 1); the k items
        with the largest keys are selected. Computed in log space for stability
        (ln(key) = ln(u_i) / w_i, which preserves the ordering).
        Returns the list of selected indices.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, index))
        top = heapq.nlargest(k, keyed)
        return [index for _, index in top]

    def _draw_with_progress(self, candidates, weights, quantity):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            indices = self.a_res_sample(weights, quantity)
        finally:
            timer.cancel()
        return [candidates[i] for i in indices]
