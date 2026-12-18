"""Lottery execution engine using weighted random sampling (A-Res algorithm)."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure"
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool)

        Returns dict mapping prize name -> list of winning employee dicts (in draw order).
        If a prize cannot be filled, its draw is terminated and it maps to an empty list.
        """
        self._validate_prizes(prizes)
        results = {}
        pool = list(employees)
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            winners = self._draw_one(pool, prize)
            if winners is None:
                print(
                    f"Not enough candidates left for {name}. Draw terminated for this prize.",
                    flush=True,
                )
                results[name] = []
                continue

            results[name] = winners
            print(f"{name} draw completed: {len(winners)} winner(s).", flush=True)

            if not prize["allow_duplicate"]:
                won_ids = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in won_ids]

        return results

    def _validate_prizes(self, prizes) -> None:
        names = set()
        for prize in prizes:
            name = prize["name"]
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")

    def _draw_one(self, pool, prize):
        """Run one prize draw with a wait notice if it takes longer than the threshold."""
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            weights = [self._weight(e, prize["weight_rule"]) for e in pool]
            return self._a_res_sample(pool, weights, prize["quantity"])
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait() -> None:
        print("Drawing, please wait...", flush=True)

    @staticmethod
    def _weight(employee: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    @staticmethod
    def _a_res_sample(candidates, weights, k):
        """Algorithm A-Res: key_i = u_i ** (1 / w_i); select the k largest keys.

        Computed in log space (log(u) / w) to avoid numerical underflow.
        Returns None if there are fewer than k candidates with positive weight.
        """
        keyed = []
        for employee, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = 1.0 - random.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, employee))
        if k > len(keyed):
            return None
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]
