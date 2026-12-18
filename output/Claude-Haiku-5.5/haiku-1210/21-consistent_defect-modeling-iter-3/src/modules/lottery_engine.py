"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Winners always remain in the global candidate pool. A prize with
    allow_duplicate=False excludes employees who already won an earlier prize.
    """

    ALGORITHM = "A-Res"
    SLOW_DRAW_SECONDS = 3.0
    MAX_PRIZES = 5

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.algorithm = self.ALGORITHM
        self.status = "idle"
        self.draw_time = None

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate
        Returns a dict mapping prize name -> list of winner dicts (copies of
        employee dicts with extra keys weight, selection_order, drawn_at).
        """
        self._validate_prizes(prizes)
        self.status = "running"
        self.draw_time = datetime.now()

        results = {}
        winner_indices = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            chosen = self._draw_prize(employees, prize, winner_indices)
            for index, _ in chosen:
                winner_indices.add(index)
            results[name] = [record for _, record in chosen]

        self.status = "completed"
        return results

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name must not be empty.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity of {name} must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for {name}.")
            if not isinstance(prize.get("allow_duplicate", False), bool):
                raise ValueError(f"allow_duplicate of {name} must be a boolean.")

    def _draw_prize(self, employees, prize, winner_indices):
        name = prize["name"]
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        allow_duplicate = prize.get("allow_duplicate", False)

        if not allow_duplicate:
            candidates = [i for i in range(len(employees)) if i not in winner_indices]
        else:
            candidates = list(range(len(employees)))

        timer = self._start_slow_timer()
        try:
            weights = self._compute_weights([employees[i] for i in candidates], rule)

            keyed = []
            for position, weight in enumerate(weights):
                if weight <= 0:
                    continue
                u = 1.0 - self._rng.random()  # u in (0, 1]
                keyed.append((math.log(u) / weight, position))

            if len(keyed) < quantity:
                print(f"Not enough candidates for {name}: required {quantity}, "
                      f"available {len(keyed)}. Draw terminated for this prize.")
                return []

            keyed.sort(reverse=True)
            chosen = []
            drawn_at = datetime.now().isoformat(timespec="seconds")
            for order, (_, position) in enumerate(keyed[:quantity], start=1):
                index = candidates[position]
                record = dict(employees[index])
                record["weight"] = weights[position]
                record["selection_order"] = order
                record["drawn_at"] = drawn_at
                chosen.append((index, record))
            return chosen
        finally:
            timer.cancel()

    def _compute_weights(self, records, rule):
        """Return normalized selection probabilities aligned with records."""
        if not records:
            return []
        if rule == "equal":
            raw = [1.0] * len(records)
        elif rule == "score":
            # Inversely proportional to participation points (+1 avoids division by zero).
            raw = [1.0 / (max(int(r["score"]), 0) + 1) for r in records]
        else:
            # Proportional to length of employment.
            raw = [float(max(int(r["tenure"]), 0)) for r in records]

        total = sum(raw)
        if total <= 0:
            # No positive metric value at all: fall back to uniform weighting.
            raw = [1.0] * len(records)
            total = float(len(records))
        return [value / total for value in raw]

    def _start_slow_timer(self):
        timer = threading.Timer(self.SLOW_DRAW_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        return timer
