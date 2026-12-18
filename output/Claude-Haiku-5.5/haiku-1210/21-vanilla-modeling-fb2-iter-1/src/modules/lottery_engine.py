"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import threading
import time

ORDINAL_NAMES = ["First", "Second", "Third", "Fourth", "Fifth"]
WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    def execute_lottery(self, employees, prizes):
        """
        Draw winners for each prize in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns dict {prize name: list of employee dicts}. A prize whose draw
        is terminated because of insufficient candidates maps to an empty list.
        """
        results = {}
        pool = list(employees)
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            ordinal = self._ordinal(position)
            print(f"Drawing {ordinal} Prize [{prize['name']}] ({position}/{total})...")

            timer = threading.Timer(WAIT_THRESHOLD_SECONDS, self._notify_wait)
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_once(pool, prize)
            finally:
                timer.cancel()

            if winners is None:
                available = self._eligible_count(pool, prize["weight_rule"])
                print(
                    f"Not enough candidates for prize [{prize['name']}]: "
                    f"required {prize['quantity']}, available {available}. "
                    "The draw for this prize has been terminated."
                )
                results[prize["name"]] = []
                continue

            results[prize["name"]] = winners
            print(f"Prize [{prize['name']}] drawn: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                winner_ids = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in winner_ids]

        return results

    def _draw_once(self, pool, prize):
        quantity = int(prize["quantity"])
        candidates = []
        for employee in pool:
            weight = self._weight(employee, prize["weight_rule"])
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            return None

        # A-Res: key = u^(1/w) with u ~ U(0,1]; computed in log form for stability.
        # The top-k keys form a weighted random sample without replacement.
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - random.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _eligible_count(self, pool, weight_rule):
        return sum(1 for e in pool if self._weight(e, weight_rule) > 0)

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return max(0.0, float(employee["score"]))
        if weight_rule == "tenure":
            return max(0.0, float(employee["tenure"]))
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    @staticmethod
    def _validate_prize(prize):
        for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
            if key not in prize:
                raise ValueError(f"Prize is missing key: {key}")
        if prize["weight_rule"] not in VALID_WEIGHT_RULES:
            raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
        if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if not isinstance(prize["allow_duplicate"], bool):
            raise ValueError("allow_duplicate must be a boolean.")

    @staticmethod
    def _ordinal(position):
        if 1 <= position <= len(ORDINAL_NAMES):
            return ORDINAL_NAMES[position - 1]
        return f"Prize #{position}"

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...")
