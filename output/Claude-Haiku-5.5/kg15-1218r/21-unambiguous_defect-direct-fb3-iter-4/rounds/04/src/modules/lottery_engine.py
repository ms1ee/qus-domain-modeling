"""Lottery execution using the A-Res weighted random sampling algorithm."""

import heapq
import math
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    def __init__(self, rng=None):
        if rng is None:
            self._rng = random.Random()
        elif isinstance(rng, int) and not isinstance(rng, bool):
            self._rng = random.Random(rng)
        elif hasattr(rng, "random") and callable(rng.random):
            self._rng = rng
        else:
            self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule"
               ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns dict mapping prize name -> list of winning employee dicts.
        Winners of prizes that do not allow repeats are removed from the
        candidate pool for subsequent prizes. If not enough candidates remain
        for a prize, that prize's draw is terminated with an empty result.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            timer = threading.Timer(
                WAIT_THRESHOLD_SECONDS,
                lambda: print("Drawing, please wait..."),
            )
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_prize(pool, prize)
            finally:
                timer.cancel()

            if winners is None:
                print(
                    f"Not enough candidates for '{name}': requested {quantity}, "
                    f"available {self._eligible_count(pool, prize)}. Draw terminated for this prize."
                )
                results[name] = []
                continue

            results[name] = winners
            print(f"'{name}' draw completed: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                winner_ids = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in winner_ids]

        return results

    # ------------------------------------------------------------ internals
    def _draw_prize(self, pool, prize):
        """Return the selected winners, or None if candidates are insufficient."""
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        candidates = []
        weights = []
        for emp in pool:
            weight = self._weight_of(emp, rule)
            if weight > 0:
                candidates.append(emp)
                weights.append(weight)

        if len(candidates) < quantity:
            return None
        return self._a_res_sample(candidates, weights, quantity)

    def _a_res_sample(self, items, weights, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Computed in log space as log(u_i) / w_i for numerical stability,
        which preserves the ordering of the original keys.
        """
        keyed = []
        for index, (item, weight) in enumerate(zip(items, weights)):
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index, item))
        top = heapq.nlargest(k, keyed, key=lambda t: (t[0], -t[1]))
        return [item for _, _, item in top]

    @staticmethod
    def _weight_of(emp, rule):
        """Individual weight; the normalised probability equals value / total value."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(emp["score"])
        if rule == "tenure":
            return float(emp["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _eligible_count(self, pool, prize):
        return sum(1 for e in pool if self._weight_of(e, prize["weight_rule"]) > 0)

    @staticmethod
    def _validate_prizes(prizes):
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
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}' quantity must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has invalid weight rule.")
