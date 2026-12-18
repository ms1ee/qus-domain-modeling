"""Weighted random sampling draws using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes lottery draws without any user input."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns dict mapping prize name -> list of winning employee dicts.

        If a prize with allow_duplicate False is drawn, its winners are removed from the
        candidate pool for subsequent prizes. If there are not enough candidates for a prize,
        that prize's draw is terminated with a notice and it receives an empty list.
        """
        pool = list(employees)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])
            if rule not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")
            if quantity <= 0:
                raise ValueError(f"Quantity must be positive for prize '{name}'.")

            print(f"Drawing {name} ({index}/{total})...")

            weighted = []
            for employee in pool:
                weight = self.compute_weight(employee, rule)
                if weight > 0:
                    weighted.append((employee, weight))

            if len(weighted) < quantity:
                print(
                    f"[Notice] Not enough candidates for {name}: need {quantity}, "
                    f"only {len(weighted)} available. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._draw_with_notice(weighted, quantity)
            results[name] = winners
            print(f"{name} drawn: {len(winners)} winner(s).")

            if not allow_duplicate:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        return results

    @staticmethod
    def compute_weight(employee, rule):
        """Individual weight before normalization.

        Normalized weight = individual metric value / total metric value. A-Res sampling is
        invariant to scaling, so the raw metric is used directly.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _draw_with_notice(self, weighted_items, k):
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(weighted_items, k)
        finally:
            timer.cancel()

    def _a_res_sample(self, weighted_items, k):
        """A-Res: key = u^(1/w) with u ~ U(0,1]; keep the k largest keys.

        Computed in log space as ln(u)/w, which preserves the ordering and avoids underflow.
        """
        keyed = []
        for employee, weight in weighted_items:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
