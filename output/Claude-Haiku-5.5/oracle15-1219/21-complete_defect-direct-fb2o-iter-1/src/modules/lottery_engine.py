"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading


VALID_RULES = ("equal", "score", "tenure")
ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth")


class LotteryEngine:
    """Runs the lottery without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, rng=None):
        # By default use the global random module so that random.seed() in the
        # caller controls the draw (reproducible and consistent with the rest
        # of the program). A custom generator may be injected for testing.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Draw prizes in the given order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        if not employees:
            raise ValueError("No employees available for the lottery.")
        if not prizes:
            raise ValueError("No prizes configured.")
        self._validate_prizes(prizes)

        results = {}
        pool = list(employees)
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {self._ordinal(index - 1)} Prize ({index}/{total})...")

            winners = self._draw_prize(pool, prize)
            if winners is None:
                print(
                    f"[!] Not enough candidates for prize '{name}': "
                    f"{prize['quantity']} needed, {len(pool)} eligible. "
                    f"Draw terminated for this prize."
                )
                results[name] = []
                continue

            results[name] = winners
            print(f"Prize '{name}' drawn: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                won_ids = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in won_ids]

        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ordinal(index):
        if index < len(ORDINALS):
            return ORDINALS[index]
        return f"#{index + 1}"

    @staticmethod
    def _validate_prizes(prizes):
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key '{key}'.")
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{prize['name']}' quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_RULES:
                raise ValueError(f"Prize '{prize['name']}' has an invalid weight rule.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"Prize '{prize['name']}' allow_duplicate must be a boolean.")

    @staticmethod
    def _compute_weights(pool, weight_rule):
        """Individual weight = individual metric value / total metric value."""
        if weight_rule == "equal":
            return [1.0] * len(pool)
        key = "score" if weight_rule == "score" else "tenure"
        values = [float(e[key]) for e in pool]
        total = sum(values)
        if total <= 0:
            return [0.0] * len(pool)
        return [v / total for v in values]

    def _draw_prize(self, pool, prize):
        quantity = prize["quantity"]
        weights = self._compute_weights(pool, prize["weight_rule"])
        eligible = sum(1 for w in weights if w > 0)
        if eligible < quantity:
            return None

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print(self.WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(pool, weights, quantity)
        finally:
            timer.cancel()

    def _a_res(self, items, weights, k):
        """A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u ~ Uniform(0, 1]; the k largest keys are selected.
        Computed in log space (log(key) = log(u) / w) to avoid numerical underflow.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [items[index] for _, index in keyed[:k]]
