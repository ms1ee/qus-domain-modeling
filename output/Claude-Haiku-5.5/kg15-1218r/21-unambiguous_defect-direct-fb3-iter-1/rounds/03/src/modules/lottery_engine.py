"""Weighted random lottery execution using the A-Res algorithm."""
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")


def compute_weights(candidates, weight_rule):
    """Normalized selection weights (sum to 1) for candidates, aligned with the input order.

    individual weight = individual metric value / total metric value.
    If the total metric is zero, the weights fall back to uniform weighting.
    """
    if weight_rule not in WEIGHT_RULES:
        raise ValueError(f"unknown weight rule: {weight_rule}")
    count = len(candidates)
    if count == 0:
        return []

    if weight_rule == "equal":
        raw = [1.0] * count
    else:
        key = "score" if weight_rule == "score" else "tenure"
        raw = [float(e[key]) for e in candidates]
        if sum(raw) <= 0:
            raw = [1.0] * count

    total = sum(raw)
    return [value / total for value in raw]


class LotteryEngine:
    """Executes multi-prize draws without any user interaction."""

    SLOW_DRAW_SECONDS = 3.0

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict {prize name: [winning employee dicts]}.
        """
        self._validate(employees, prizes)
        self.warnings = []
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            weights = compute_weights(candidates, prize["weight_rule"])
            eligible = [(e, w) for e, w in zip(candidates, weights) if w > 0]

            if len(eligible) < quantity:
                message = (f"Not enough candidates for '{name}': need {quantity}, "
                           f"available {len(eligible)}. Draw for this prize terminated.")
                self.warnings.append(message)
                print(message)
                results[name] = []
                continue

            winners = self._draw_with_timer(eligible, quantity)
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    def a_res_sample(self, weighted_items, k):
        """A-Res weighted sampling without replacement.

        weighted_items: list of (item, normalized_weight).
        Each item gets key = u ** (1 / w) with u ~ Uniform(0, 1]; the k largest keys win.
        Computed in log space as log(u) / w for numerical stability.
        """
        keyed = []
        for item, weight in weighted_items:
            if weight <= 0:
                continue
            u = 1.0 - self.rng.random()  # in (0, 1]
            keyed.append((math.log(u) / weight, item))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in keyed[:k]]

    def _draw_with_timer(self, eligible, quantity):
        timer = threading.Timer(self.SLOW_DRAW_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self.a_res_sample(eligible, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _validate(employees, prizes):
        if not prizes:
            raise ValueError("at least one prize is required")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"prize is missing key '{key}'")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"quantity of '{prize['name']}' must be a positive integer")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"invalid weight rule for '{prize['name']}'")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate of '{prize['name']}' must be a boolean")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"employee is missing key '{key}'")
