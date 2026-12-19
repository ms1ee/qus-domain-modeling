"""Weighted random sampling (A-Res) lottery engine."""
import math
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_MESSAGE_DELAY = 3.0


class LotteryEngine:
    def __init__(self, rng=None, wait_threshold=WAIT_MESSAGE_DELAY):
        # By default use the global random module so that random.seed() applies.
        self.rng = rng if rng is not None else random
        self.wait_threshold = wait_threshold

    @staticmethod
    def weight_of(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def a_res_sample(self, candidates, quantity, weight_rule):
        """Algorithm A-Res: key = u^(1/w); select the `quantity` largest keys.

        Computed in log space (log(key) = log(u) / w) for numerical stability,
        which preserves the ordering of the keys.
        """
        keyed = []
        for employee in candidates:
            weight = self.weight_of(employee, weight_rule)
            if weight <= 0:
                continue
            u = 1.0 - self.rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _timed_draw(self, candidates, quantity, weight_rule):
        timer = threading.Timer(
            self.wait_threshold,
            lambda: print("Drawing, please wait...", flush=True),
        )
        timer.daemon = True
        timer.start()
        try:
            return self.a_res_sample(candidates, quantity, weight_rule)
        finally:
            timer.cancel()

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            name = prize["name"]
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}': {prize['weight_rule']}")

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order and return {prize name: [winner employee dicts]}."""
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            weight_rule = prize["weight_rule"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            pool = [e for e in employees if e["employee_id"] not in excluded_ids]
            eligible = [e for e in pool if self.weight_of(e, weight_rule) > 0]
            if len(eligible) < quantity:
                print(
                    f"Notice: not enough candidates for {name} "
                    f"(needed {quantity}, available {len(eligible)}). "
                    f"Draw terminated for this prize.",
                    flush=True,
                )
                results[name] = []
                continue

            winners = self._timed_draw(eligible, quantity, weight_rule)
            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)
        return results
