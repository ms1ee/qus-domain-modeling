"""Weighted random lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # None means: use the global random module at draw time, so that
        # random.seed() and random-source patches take effect.
        self._rng = rng

    def _random_source(self):
        return self._rng if self._rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winners (employee dicts).
        A prize that cannot be drawn maps to an empty list.
        """
        pool = [dict(e) for e in employees]
        results = {}
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            winners = self._draw_prize(pool, prize)
            if winners is None:
                results[name] = []
                continue

            results[name] = winners
            print(f"{name} draw completed: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    # ------------------------------------------------------------ internals
    def _validate_prize(self, prize):
        quantity = prize.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(f"Invalid quantity for prize {prize.get('name')!r}.")
        if prize.get("weight_rule") not in self.VALID_RULES:
            raise ValueError(f"Invalid weight rule for prize {prize.get('name')!r}.")
        if not isinstance(prize.get("allow_duplicate"), bool):
            raise ValueError(f"allow_duplicate must be bool for prize {prize.get('name')!r}.")

    def _draw_prize(self, pool, prize):
        """Return the winners for one prize, or None if the draw is terminated."""
        name = prize["name"]
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        if rule == "equal":
            weights = [1.0] * len(pool)
        else:
            metric_key = "score" if rule == "score" else "tenure"
            metrics = [float(e[metric_key]) for e in pool]
            total_metric = sum(metrics)
            if total_metric <= 0:
                print(f"No candidate has a positive {rule} weight for {name}. "
                      f"Draw terminated.")
                return None
            # individual weight = individual metric / total metric
            weights = [m / total_metric for m in metrics]

        eligible = [(idx, w) for idx, w in enumerate(weights) if w > 0]
        if len(eligible) < quantity:
            print(f"Not enough candidates for {name}: need {quantity}, "
                  f"available {len(eligible)}. Draw terminated.")
            return None

        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        notice.daemon = True
        notice.start()
        try:
            chosen = self._a_res_sample(eligible, quantity)
        finally:
            notice.cancel()

        return [dict(pool[idx]) for idx in chosen]

    def _uniform_open_zero(self, source):
        """Return u in (0, 1) drawn as source.random(), retrying on exact 0."""
        u = source.random()
        while u <= 0.0:
            u = source.random()
        return u

    def _a_res_sample(self, eligible, k):
        """A-Res weighted sampling without replacement.

        For each item with weight w, draw u = random() and compute the key
        u^(1/w); the k items with the largest keys are selected. The
        logarithm log(u) / w is compared instead, giving the same ranking
        without numerical underflow.
        """
        source = self._random_source()
        keyed = []
        for idx, weight in eligible:
            u = self._uniform_open_zero(source)
            key = math.log(u) / weight
            keyed.append((key, idx))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [idx for _, idx in keyed[:k]]
