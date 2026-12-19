"""Weighted random draw engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes prize draws in order without any user input.

    A-Res (Efraimidis and Spirakis): each candidate with weight w receives the
    key u ** (1 / w), where u is uniform in (0, 1]. The k candidates with the
    largest keys form the sample. Keys are compared in log space
    (log(u) / w) to avoid numerical underflow.

    Winner handling: a prize's winners are removed from the candidate pool for
    later prizes when that prize has allow_duplicate == False. Winners of prizes
    with allow_duplicate == True remain eligible for later prizes. Within a single
    prize, nobody can win twice.
    """

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes) -> dict:
        """Run the draw.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize whose candidate pool is too small is terminated and maps to [].
        """
        results = {}
        pool = list(employees)
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            quantity = prize["quantity"]
            weight_rule = prize["weight_rule"]
            allow_duplicate = prize["allow_duplicate"]

            print(f"Drawing {name} ({position}/{total_prizes})...")
            winners = self._timed_draw(pool, quantity, weight_rule)

            if winners is None:
                print(
                    f"Not enough candidates for {name}: {len(pool)} available, "
                    f"{quantity} required. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            if not allow_duplicate:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        return results

    def draw(self, candidates, quantity: int, weight_rule: str):
        """Sample `quantity` candidates with A-Res. Returns None if not enough candidates."""
        if quantity > len(candidates):
            return None
        keys = []
        for index, candidate in enumerate(candidates):
            weight = self.weight_of(candidate, weight_rule)
            if weight <= 0:
                continue
            u = self._uniform_open()
            keys.append((math.log(u) / weight, index))
        if len(keys) < quantity:
            return None
        top = heapq.nlargest(quantity, keys)
        return [candidates[index] for _, index in top]

    def weight_of(self, employee: dict, weight_rule: str) -> float:
        """Individual raw weight according to the weighting rule."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def compute_probabilities(self, candidates, weight_rule: str) -> list:
        """Normalized selection weights: individual weight / total weight."""
        weights = [self.weight_of(candidate, weight_rule) for candidate in candidates]
        total = sum(weights)
        if total <= 0:
            return [0.0 for _ in weights]
        return [weight / total for weight in weights]

    def _timed_draw(self, pool, quantity, weight_rule):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            return self.draw(pool, quantity, weight_rule)
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...")

    def _uniform_open(self) -> float:
        """Uniform random number in (0, 1], never exactly zero."""
        u = self._rng.random()
        while u <= 0.0:
            u = self._rng.random()
        return u

    @staticmethod
    def _validate_prize(prize: dict) -> None:
        quantity = prize.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
            raise ValueError("Prize weight_rule must be 'equal', 'score' or 'tenure'.")
