"""Lottery execution using the A-Res weighted random sampling algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None, wait_threshold: float = None, output=None):
        # By default use the global `random` module so that random.seed(...)
        # and random-module patches affect the draws.
        self._rng = rng if rng is not None else random
        self._wait_threshold = (wait_threshold if wait_threshold is not None
                                else self.WAIT_THRESHOLD_SECONDS)
        self._print = output if output is not None else print

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """Draw all prizes in order.

        employee: {"name", "employee_id", "score", "tenure"}
        prize: {"name", "quantity", "weight_rule", "allow_duplicate"}

        Returns {prize name: [winning employee dicts]} in prize order.

        Repeat-win rules:
        - A winner of a prize with allow_duplicate False is removed from the
          candidate pool of all subsequent prizes.
        - A prize with allow_duplicate False never draws anyone who has already
          won any earlier prize.
        - A prize with allow_duplicate True draws from the full pool (subject to
          the removal rule above caused by earlier prizes).

        If the candidate pool is smaller than the quantity, the draw for that
        prize is terminated and it receives an empty list.
        """
        self._validate_inputs(prizes)
        results = {}
        removed_ids = set()     # winners of earlier prizes that disallow repeats
        all_winner_ids = set()  # winners of every earlier prize
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            self._print(f"Drawing {name} ({position}/{total})...")
            excluded = set(removed_ids)
            if not prize["allow_duplicate"]:
                excluded |= all_winner_ids
            pool = [emp for emp in employees if emp["employee_id"] not in excluded]
            winners = self._draw_prize(pool, prize)
            results[name] = winners
            winner_ids = {w["employee_id"] for w in winners}
            all_winner_ids.update(winner_ids)
            if not prize["allow_duplicate"]:
                removed_ids.update(winner_ids)
        self._print("All prizes drawn.")
        return results

    # ------------------------------------------------------------ internals
    def _validate_inputs(self, prizes: list) -> None:
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError("Prize names must be non-empty and unique.")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Invalid quantity for prize '{name}'.")
            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")

    def _weight(self, employee: dict, rule: str) -> float:
        # Normalized weight w_i = metric_i / total_metric has the same ordering
        # as the raw metric, and A-Res depends only on ordering/relative size.
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _draw_prize(self, pool: list, prize: dict) -> list:
        name = prize["name"]
        quantity = prize["quantity"]
        if len(pool) < quantity:
            self._print(f"Not enough candidates for {name}: need {quantity}, "
                        f"available {len(pool)}. Draw for this prize is terminated.")
            return []

        weighted = [(emp, self._weight(emp, prize["weight_rule"])) for emp in pool]

        timer = threading.Timer(self._wait_threshold, self._print, args=(self.WAIT_MESSAGE,))
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(weighted, quantity)
        finally:
            timer.cancel()

    def _weighted_sample(self, weighted: list, k: int) -> list:
        """A-Res: key_i = u_i^(1/w_i) with u_i ~ U(0,1]; keep the k largest keys.

        Computed in log space: log(key_i) = log(u_i) / w_i, which preserves ordering.
        Items with zero weight have probability zero of being chosen while
        positive-weight candidates remain; they get key -inf and are only used
        when the positive-weight candidates are exhausted.
        """
        keyed = []
        for index, (_, weight) in enumerate(weighted):
            u = 1.0 - self._rng.random()  # in (0, 1]
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, index))
        top = heapq.nlargest(k, keyed)
        return [dict(weighted[index][0]) for _, index in top]
