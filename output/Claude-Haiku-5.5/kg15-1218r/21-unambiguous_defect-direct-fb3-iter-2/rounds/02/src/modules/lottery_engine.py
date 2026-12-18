"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


WAIT_NOTICE_SECONDS = 3.0
VALID_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes multi-prize weighted draws without requiring user input."""

    def __init__(self, seed=None):
        # Use the module-level random functions unless a seed is requested,
        # so globally seeded / patched random behaves as expected.
        self._rng = random if seed is None else random.Random(seed)

    @staticmethod
    def weight_of(employee, rule):
        """Return the raw A-Res weight of an employee under a rule.

        Normalised weights (metric / total metric) produce the same sampling
        distribution, so the raw metric value is used directly.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def execute_lottery(self, employees, prizes):
        """Run the draw for all prizes in order.

        Returns a dict mapping prize name -> list of winning employees (in
        winning order). Prizes are drawn in the order given.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({index}/{total})...")

            eligible = [e for e in pool if self.weight_of(e, rule) > 0]
            if len(eligible) < quantity:
                print(
                    f"Notice: not enough candidates for {name} "
                    f"(required {quantity}, available {len(eligible)}). "
                    "The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            winners = self._timed_draw(eligible, quantity, rule)
            results[name] = winners

            if not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

            print(f"{name} draw completed: {len(winners)} winner(s).")

        return results

    def _timed_draw(self, candidates, quantity, rule):
        notice = threading.Timer(
            WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        notice.daemon = True
        notice.start()
        try:
            return self._a_res_select(candidates, quantity, rule)
        finally:
            notice.cancel()

    def _a_res_select(self, candidates, quantity, rule):
        """A-Res: key_i = u_i^(1/w_i); keep the top-k keys.

        Computed in log space for numerical stability:
        ln(key_i) = ln(u_i) / w_i, which preserves the ordering.
        """
        keyed = []
        for index, employee in enumerate(candidates):
            weight = self.weight_of(employee, rule)
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            log_key = math.log(u) / weight
            keyed.append((log_key, index))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:quantity]]

    @staticmethod
    def _validate_prizes(prizes):
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")
