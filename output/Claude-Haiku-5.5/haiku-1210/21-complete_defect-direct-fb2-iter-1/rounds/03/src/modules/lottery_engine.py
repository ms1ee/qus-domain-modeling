"""Lottery execution engine based on weighted random sampling (A-Res)."""

import heapq
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_MESSAGE_DELAY_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    def __init__(self, seed=None, wait_delay=WAIT_MESSAGE_DELAY_SECONDS):
        # Without an explicit seed, use the global random module so that the
        # draw follows the process-wide random state (seedable/patchable).
        self._rng = random.Random(seed) if seed is not None else random
        self._wait_delay = wait_delay

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order and return {prize name: [winner employees]}.

        employee: dict with keys "name", "employee_id", "score", "tenure"
        prize: dict with keys "name", "quantity", "weight_rule", "allow_duplicate"
        """
        results = {}
        drawn_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            print(f"Drawing {prize['name']} ({index}/{total})...", flush=True)
            winners = self._draw_prize(employees, prize, drawn_ids)
            results[prize["name"]] = winners

        return results

    @staticmethod
    def _validate_prize(prize):
        quantity = prize.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(f"Invalid quantity for prize '{prize.get('name')}'.")
        if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
            raise ValueError(f"Invalid weight rule for prize '{prize.get('name')}'.")

    def _draw_prize(self, employees, prize, drawn_ids):
        quantity = prize["quantity"]
        allow_duplicate = bool(prize["allow_duplicate"])

        if allow_duplicate:
            pool = list(employees)
        else:
            pool = [e for e in employees if e["employee_id"] not in drawn_ids]

        weights = self._compute_weights(pool, prize["weight_rule"])
        candidates = [(emp, weight) for emp, weight in zip(pool, weights) if weight > 0]

        if len(candidates) < quantity:
            print(
                f"Not enough candidates for {prize['name']}: need {quantity}, "
                f"available {len(candidates)}. Draw terminated for this prize."
            )
            return []

        timer = self._start_wait_timer()
        try:
            selected = self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

        for employee in selected:
            drawn_ids.add(employee["employee_id"])
        return selected

    def _start_wait_timer(self):
        timer = threading.Timer(
            self._wait_delay, lambda: print("Drawing, please wait...", flush=True)
        )
        timer.daemon = True
        timer.start()
        return timer

    def _compute_weights(self, pool, weight_rule):
        """Return the raw A-Res weights.

        A-Res ordering is invariant to scaling all weights by a constant, so the
        raw metric values (points or tenure) are used directly. This is equivalent
        to the normalized weight metric / total and avoids numerical underflow.
        """
        if weight_rule == "equal":
            return [1.0] * len(pool)

        metric_name = "score" if weight_rule == "score" else "tenure"
        metrics = [float(e[metric_name]) for e in pool]
        if sum(metrics) <= 0:
            print(
                f"No positive {metric_name} values in the candidate pool; "
                "falling back to uniform weighting."
            )
            return [1.0] * len(pool)
        return metrics

    def _a_res_sample(self, candidates, quantity):
        """Algorithm A-Res (Efraimidis & Spirakis).

        For each candidate i with weight w_i, draw u_i uniformly from (0, 1]
        and compute key_i = u_i ** (1 / w_i). The k items with the largest keys
        form the weighted sample without replacement.
        """
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # u in (0, 1]
            key = u ** (1.0 / weight)
            keyed.append((key, employee))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]
