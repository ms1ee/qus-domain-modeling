"""Lottery execution using weighted random sampling (A-Res algorithm)."""
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw prizes in the given order.

        employee: dict with keys name, employee_id, score, tenure.
        prize: dict with keys name, quantity, weight_rule ("equal"|"score"|"tenure"),
               allow_duplicate (bool).

        Winners of a prize with allow_duplicate False are removed from the candidate
        pool for all subsequent prizes. If a prize has too few candidates, its draw is
        terminated with an empty result.

        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate(prizes)
        results = {}
        removed_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")
            candidates = [e for e in employees if e["employee_id"] not in removed_ids]
            if len(candidates) < quantity:
                print(f"Warning: not enough candidates for '{name}' "
                      f"(needed {quantity}, available {len(candidates)}). "
                      f"Draw for this prize is terminated.")
                results[name] = []
                continue
            winners = self._timed_draw(candidates, prize)
            if winners is None:
                print(f"Warning: not enough weighted candidates for '{name}'. "
                      f"Draw for this prize is terminated.")
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                removed_ids.update(w["employee_id"] for w in winners)
        return results

    def _validate(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Prize names must be unique: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity must be a positive integer: {prize['name']}")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate must be a boolean: {prize['name']}")

    def _timed_draw(self, candidates, prize):
        """Run one draw, printing a wait message if it takes longer than the threshold."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            weights = self._compute_weights(candidates, prize["weight_rule"])
            return self._a_res_sample(candidates, weights, prize["quantity"])
        finally:
            timer.cancel()

    def _compute_weights(self, candidates, rule):
        """Normalized weights: individual weight = individual value / total value."""
        count = len(candidates)
        if rule == "equal":
            return [1.0 / count] * count
        key = "score" if rule == "score" else "tenure"
        values = [max(float(e[key]), 0.0) for e in candidates]
        total = sum(values)
        if total <= 0:
            print("Warning: total metric value is zero; falling back to uniform weighting.")
            return [1.0 / count] * count
        return [v / total for v in values]

    def _a_res_sample(self, candidates, weights, k):
        """Weighted sampling without replacement using the A-Res algorithm.

        Each item gets key u^(1/w) with u ~ U(0,1); computed in log space as
        log(u) / w for numerical stability. The k items with the largest keys win.
        Returns None if fewer than k items have positive weight.
        """
        keyed = []
        for emp, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, emp))
        if len(keyed) < k:
            return None
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:k]]
