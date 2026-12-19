"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input.

    Weighted sampling uses Efraimidis-Spirakis A-Res: each eligible employee i
    with weight w_i receives key u_i^(1/w_i) where u_i ~ Uniform(0, 1]; the k
    employees with the largest keys are selected. Weights are proportional to
    the individual metric (1 for uniform, participation points, or tenure),
    which is equivalent to w_i = metric_i / total_metric after normalization.

    Repeat rule: a winner of a prize with allow_duplicate=False is removed from
    the candidate pool of all subsequent prizes. Winners of a prize with
    allow_duplicate=True remain eligible for later prizes.
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts
        (empty list when the draw for that prize was terminated).
        """
        self._validate_prizes(prizes)

        results = {}
        blocked_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            candidates = [e for e in employees if e["employee_id"] not in blocked_ids]
            winners = self._draw_prize(candidates, prize)

            if winners is None:
                print(f"Draw for {name} terminated due to insufficient candidates.", flush=True)
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                blocked_ids.update(w["employee_id"] for w in winners)

        return results

    def _draw_prize(self, candidates, prize):
        name = prize["name"]
        quantity = prize["quantity"]

        weighted = []
        for emp in candidates:
            weight = self._weight(emp, prize["weight_rule"])
            if weight > 0:
                weighted.append((emp, weight))

        if len(weighted) < quantity:
            print(
                f"Not enough eligible candidates for {name}: "
                f"{quantity} required, {len(weighted)} available.",
                flush=True,
            )
            return None

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._show_wait_message)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(weighted, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, weighted, k):
        keyed = []
        for emp, weight in weighted:
            u = 1.0 - self._rng.random()  # in (0, 1], avoids log(0)
            key = math.log(u) / weight    # monotone transform of u ** (1 / weight)
            keyed.append((key, emp))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [dict(emp) for _, emp in top]

    @staticmethod
    def _weight(emp, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(emp["score"])
        if rule == "tenure":
            return float(emp["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    @staticmethod
    def _show_wait_message():
        print("Drawing, please wait...", flush=True)

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)

            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of {name} must be a positive integer.")

            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for {name}: {prize.get('weight_rule')}")

            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of {name} must be a boolean.")
