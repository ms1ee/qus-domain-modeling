"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5


class LotteryEngine:
    """Executes multi-prize draws without user input.

    Eligibility rule: every employee always stays in the candidate pool. For a
    prize with allow_duplicate=False, employees who already won an earlier prize
    are excluded from that prize; with allow_duplicate=True they remain eligible.
    Within a single prize, a person can win at most once.
    """

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None, wait_threshold=None):
        self._rng = rng or random.Random()
        self.wait_threshold = (
            self.WAIT_THRESHOLD_SECONDS if wait_threshold is None else wait_threshold
        )

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        Returns a dict mapping prize name -> list of winning employee dicts.
        A prize whose draw cannot be completed maps to an empty list.
        """
        self._validate_prizes(prizes)
        results = {}
        winners_seen = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = self._candidates(employees, prize, winners_seen)
            selected = self._weighted_sample(candidates, prize["quantity"], prize["weight_rule"])

            if selected is None:
                print(
                    f"Not enough eligible candidates for '{name}' "
                    f"(needed {prize['quantity']}). The draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = selected
            for emp in selected:
                winners_seen.add(emp["employee_id"])

        return results

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize["name"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")

    @staticmethod
    def _candidates(employees, prize, winners_seen):
        if prize["allow_duplicate"]:
            return list(employees)
        return [e for e in employees if e["employee_id"] not in winners_seen]

    @staticmethod
    def _compute_weights(candidates, rule):
        n = len(candidates)
        if n == 0:
            return []
        if rule == "equal":
            return [1.0] * n
        if rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / (max(e["score"], 0) + 1.0) for e in candidates]
        elif rule == "tenure":
            # Probability proportional to length of employment.
            metrics = [float(max(e["tenure"], 0)) for e in candidates]
            if sum(metrics) <= 0:
                return [1.0] * n
        else:
            raise ValueError(f"Invalid weight rule: {rule}")
        total = sum(metrics)
        return [m / total for m in metrics]

    def _weighted_sample(self, candidates, k, rule):
        """A-Res weighted sampling without replacement. Returns None if not enough candidates."""
        weights = self._compute_weights(candidates, rule)
        eligible = [(idx, w) for idx, w in enumerate(weights) if w > 0]
        if len(eligible) < k:
            return None

        timer = threading.Timer(self.wait_threshold, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for idx, w in eligible:
                u = 1.0 - self._rng.random()  # u in (0, 1]
                # A-Res key = u ** (1 / w); comparing log(u) / w gives the same order.
                key = math.log(u) / w
                keyed.append((key, idx))
            top = heapq.nlargest(k, keyed)
        finally:
            timer.cancel()

        return [candidates[idx] for _, idx in top]
