"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

LONG_DRAW_SECONDS = 3.0
WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Prizes are drawn in the given order. Winners remain in the candidate pool
    unless a prize disallows repeated wins: then its winners are removed from
    the pool for all subsequent prizes. Within one prize, no employee wins twice.
    If a prize has fewer candidates than its quantity, that prize's draw is
    terminated (empty result) and a warning is printed.

    By default the global `random` module is used, so random.seed() and
    random.random() patching control the draws. An explicit generator with a
    random() method may be injected via `rng`.
    """

    def __init__(self, rng=None):
        self._rng = rng

    def _uniform(self):
        if self._rng is not None:
            return self._rng.random()
        return random.random()

    def execute_lottery(self, employees, prizes):
        results = {}
        removed_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            weight_rule = prize.get("weight_rule", "equal")
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            if weight_rule not in WEIGHT_RULES:
                raise ValueError(f"未知的加权规则：{weight_rule}")

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [e for e in employees if e["employee_id"] not in removed_ids]
            pairs = self._weigh(candidates, weight_rule)

            if len(pairs) < quantity:
                print(
                    f"Warning: not enough candidates for '{name}' "
                    f"(need {quantity}, available {len(pairs)}). Draw terminated for this prize."
                )
                results[name] = []
                continue

            selected = self._timed_draw(pairs, quantity)
            results[name] = selected
            if not allow_duplicate:
                removed_ids.update(e["employee_id"] for e in selected)
            print(f"{name} draw completed: {len(selected)} winner(s).")

        return results

    def _weigh(self, candidates, weight_rule):
        """Return (employee, normalized_weight) pairs with positive weight only.

        equal: every candidate has raw weight 1.
        score: raw weight inversely proportional to points, 1 / points
               (points of 0 are treated as 1 to keep the weight finite).
        tenure: raw weight = tenure (individual / total); falls back to uniform
                if every candidate has zero tenure.
        """
        if not candidates:
            return []
        if weight_rule == "score":
            raw = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        elif weight_rule == "tenure":
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]
            if sum(raw) <= 0:
                raw = [1.0] * len(candidates)
        else:
            raw = [1.0] * len(candidates)

        total = sum(raw)
        weights = [w / total for w in raw]
        return [(e, w) for e, w in zip(candidates, weights) if w > 0]

    def _a_res(self, pairs, quantity):
        """Weighted random sampling without replacement (A-Res).

        For each item with weight w, u = random() in [0, 1) and key = u^(1/w).
        The k items with the largest keys are selected. Computed in log domain
        for numerical stability: log(key) = log(u) / w, where u = 0 gives -inf.
        """
        keyed = []
        for index, (employee, weight) in enumerate(pairs):
            u = self._uniform()
            log_key = math.log(u) / weight if u > 0.0 else -math.inf
            keyed.append((log_key, index, employee))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [employee for _, _, employee in keyed[:quantity]]

    def _timed_draw(self, pairs, quantity):
        timer = threading.Timer(LONG_DRAW_SECONDS, _announce_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(pairs, quantity)
        finally:
            timer.cancel()


def _announce_wait():
    print("Drawing, please wait...")
