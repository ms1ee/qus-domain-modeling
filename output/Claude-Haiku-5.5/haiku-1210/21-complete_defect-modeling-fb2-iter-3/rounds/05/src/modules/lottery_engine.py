"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5
DRAW_WAIT_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Runs the lottery in prize order without requiring user input.

    Employee dict keys: name, employee_id, score, tenure.
    Prize dict keys: name, quantity, weight_rule, allow_duplicate.

    Repeat rule: a person who already won an earlier prize is only eligible
    for a later prize if that later prize has allow_duplicate=True.
    Within a single prize, winners are always distinct people.
    """

    def __init__(self, random_source=None):
        self.algorithm = "A-Res"
        self.started_at = None
        self.completed_at = None
        self.status = "idle"
        # Use the module-level random functions by default so that random.seed()
        # and random-number patching behave as expected.
        self._rng = random_source if random_source is not None else random

    def execute_lottery(self, employees, prizes):
        self._validate_prizes(prizes)
        self.started_at = datetime.now()
        self.status = "running"
        results = {}
        previous_winner_ids = set()
        total = len(prizes)

        try:
            for index, prize in enumerate(prizes, start=1):
                name = prize["name"]
                quantity = prize["quantity"]
                print(f"Drawing {name} ({index}/{total})...")

                candidates = self._eligible_candidates(employees, prize, previous_winner_ids)
                weights = [self._weight(candidate, prize["weight_rule"]) for candidate in candidates]

                # If the chosen metric is zero for every candidate, no probability
                # distribution exists; fall back to uniform weighting so the draw stays random.
                if sum(weights) <= 0 and prize["weight_rule"] != "equal":
                    weights = [1.0 for _ in candidates]

                available = sum(1 for weight in weights if weight > 0)

                if available < quantity:
                    print(
                        f"Prize '{name}': not enough candidates (required {quantity}, "
                        f"available {available}). The draw for this prize has been terminated."
                    )
                    results[name] = []
                    continue

                winners = self._timed_weighted_sample(candidates, weights, quantity)
                results[name] = winners
                previous_winner_ids.update(winner["employee_id"] for winner in winners)

            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        finally:
            self.completed_at = datetime.now()

        return results

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize must be configured.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"No more than {MAX_PRIZES} prizes can be configured.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Each prize must have a name.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")

    def _eligible_candidates(self, employees, prize, previous_winner_ids):
        if prize["allow_duplicate"]:
            return list(employees)
        return [e for e in employees if e["employee_id"] not in previous_winner_ids]

    def _weight(self, employee, weight_rule):
        """Unnormalised weight; the normalised weight is value / total, which A-Res does not need."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _timed_weighted_sample(self, candidates, weights, quantity):
        timer = threading.Timer(
            DRAW_WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, weights, quantity):
        """A-Res: key_i = u_i ** (1 / w_i) with u_i = random(); keep the `quantity` largest keys."""
        keyed = []
        for candidate, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = self._rng.random()
            key = u ** (1.0 / weight)
            keyed.append((key, candidate))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidate for _, candidate in keyed[:quantity]]
