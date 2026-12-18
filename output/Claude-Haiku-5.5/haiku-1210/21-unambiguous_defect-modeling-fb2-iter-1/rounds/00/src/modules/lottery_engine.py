"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes multi-prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.last_results = {}

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        if not prizes:
            self.last_results = {}
            return {}
        self._validate_prizes(prizes)

        results = {}
        excluded_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({position}/{total})...")

            pool = [e for e in employees if e["employee_id"] not in excluded_ids]
            eligible = [e for e in pool if self._weight(e, rule) > 0]

            if len(eligible) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(eligible)}. The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
            timer.daemon = True
            timer.start()
            try:
                winners = self._weighted_sample(eligible, quantity, rule)
            finally:
                timer.cancel()

            results[name] = winners
            for winner in winners:
                print(f"  Winner: {winner['name']} ({winner['employee_id']})")

            if not allow_duplicate:
                excluded_ids.update(w["employee_id"] for w in winners)

        self.last_results = results
        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")

    def _weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _weighted_sample(self, candidates, k, rule):
        """A-Res: key_i = u_i^(1/w_i); keep the k largest keys.

        Computed in log space (log(u_i) / w_i), which preserves the ordering
        and avoids numerical underflow.
        """
        keyed = []
        for employee in candidates:
            weight = self._weight(employee, rule)
            u = 1.0 - random.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]

    def _validate_prizes(self, prizes):
        for prize in prizes:
            if not prize.get("name"):
                raise ValueError("Every prize must have a name.")
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{prize['name']}' must have a positive integer quantity.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{prize['name']}' has an invalid weight rule.")
