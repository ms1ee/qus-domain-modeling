"""Weighted lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Algorithm A-Res (weighted random sampling without replacement):
    for each candidate with weight w, draw u = random() in (0, 1) and compute
    key = u^(1/w); the k candidates with the largest keys are selected.
    The computation is carried out in log space (log(u) / w) for numerical
    stability, which preserves the ordering of the keys. A candidate with
    weight 0 has key -infinity, so it is selected only when there are not
    enough positive-weight candidates.

    Weight rules (individual weight = individual metric value / total metric value):
      * equal:  metric = 1 for everyone.
      * score:  metric = 1 / participation points (points near 0 get a very
                large metric, i.e. inverse proportionality is kept).
      * tenure: metric = length of employment in months.

    Eligibility rules:
      * Winners of a prize with allow_duplicate=True stay in the candidate pool
        for subsequent prizes.
      * Winners of a prize with allow_duplicate=False are excluded from the
        candidate pool of subsequent prizes (no repeated wins).
      * Within one prize, winners are always distinct people.
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MIN_POINTS = 1e-9

    def __init__(self, seed=None):
        # Without a seed, use the standard module-level generator so that
        # random.seed() / random.random() control the draws.
        self._rng = random if seed is None else random.Random(seed)
        self.messages = []

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict {prize name: [winner employee dicts]}.
        A prize whose candidate pool is too small is terminated and maps to [].
        """
        self._validate_prizes(prizes)
        self.messages = []
        results = {}
        blocked = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            candidates = [e for e in employees if e["employee_id"] not in blocked]
            if len(candidates) < quantity:
                message = (
                    f"Draw for '{name}' terminated: need {quantity} candidate(s), "
                    f"but only {len(candidates)} available."
                )
                self.messages.append(message)
                print(message, flush=True)
                results[name] = []
                continue

            winners = self._draw_with_notice(candidates, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                blocked.update(w["employee_id"] for w in winners)

        return results

    def _draw_with_notice(self, candidates, prize):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(
                candidates, prize["quantity"], prize["weight_rule"]
            )
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...", flush=True)

    def _uniform_open(self):
        """Uniform random number in (0, 1)."""
        while True:
            u = self._rng.random()
            if 0.0 < u < 1.0:
                return u

    def _a_res_sample(self, candidates, k, rule):
        weights = self._compute_weights(candidates, rule)
        keyed = []
        for employee, weight in zip(candidates, weights):
            if weight <= 0.0:
                key = float("-inf")  # zero weight: never preferred
            else:
                u = self._uniform_open()
                key = math.log(u) / weight  # log of u^(1/w)
            keyed.append((key, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    def _compute_weights(self, candidates, rule):
        """Individual weight = individual metric value / total metric value."""
        if rule == "equal":
            raw = [1.0] * len(candidates)
        elif rule == "score":
            # Probability inversely proportional to participation points.
            raw = [1.0 / max(float(e["score"]), self.MIN_POINTS) for e in candidates]
        elif rule == "tenure":
            # Probability proportional to length of employment.
            raw = [max(0, e["tenure"]) for e in candidates]
            if sum(raw) == 0:
                raw = [1.0] * len(candidates)
        else:
            raise ValueError(f"unknown weight rule: {rule}")

        total = float(sum(raw))
        return [value / total for value in raw]

    def _validate_prizes(self, prizes):
        if not isinstance(prizes, (list, tuple)):
            raise ValueError("prizes must be a list")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("prize name must not be empty")
            if name in names:
                raise ValueError(f"duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"quantity of '{name}' must be a positive integer")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"invalid weight rule for '{name}'")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of '{name}' must be a boolean")
