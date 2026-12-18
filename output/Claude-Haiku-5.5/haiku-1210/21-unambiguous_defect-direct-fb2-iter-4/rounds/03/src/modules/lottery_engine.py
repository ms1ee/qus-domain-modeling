"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes multi-prize draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        Returns a dict mapping prize name -> list of winning employees.
        Winner elimination rules:
          * a person who won a prize that disallows repeats is removed from all later prizes;
          * a prize that disallows repeats never selects anyone who already won a prize.
        If not enough candidates remain for a prize, that prize's draw is terminated
        with a prompt and an empty list is recorded for it.
        """
        self._validate(prizes)
        results = {}
        won_ids = set()
        blocked_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            allow_duplicate = bool(prize["allow_duplicate"])
            print(f"Drawing {name} ({index}/{total})...")

            pool = []
            for employee in employees:
                employee_id = employee["employee_id"]
                if employee_id in blocked_ids:
                    continue
                if not allow_duplicate and employee_id in won_ids:
                    continue
                pool.append(employee)

            winners = self._draw_with_notice(pool, prize)
            if winners is None:
                print(
                    f"Prompt: not enough eligible candidates for '{name}' "
                    f"(requested {prize['quantity']}). Draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])
                if not allow_duplicate:
                    blocked_ids.add(winner["employee_id"])

        return results

    # ------------------------------------------------------------------
    def _draw_with_notice(self, pool, prize):
        """Run one A-Res draw, printing a wait notice if it takes longer than 3 seconds."""
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_select(pool, prize)
        finally:
            timer.cancel()

    def _a_res_select(self, pool, prize):
        """A-Res weighted sampling without replacement.

        Each candidate i with weight w_i gets key k_i = u_i ** (1 / w_i), u_i ~ U(0, 1).
        The candidates with the largest keys are selected. The logarithmic form
        log(u_i) / w_i is used for numerical stability (same ordering).
        Uses the module-level random generator so that random.seed() controls the draw.
        Returns None when there are not enough candidates with positive weight.
        """
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        keyed = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight <= 0:
                continue
            u = random.random()
            while u <= 0.0:
                u = random.random()
            keyed.append((math.log(u) / weight, employee))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(float(employee["score"]), 0.0)
        if rule == "tenure":
            return max(float(employee["tenure"]), 0.0)
        raise ValueError(f"unknown weight rule: {rule}")

    def _validate(self, prizes):
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("prize quantity must be a positive integer")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"unknown weight rule: {prize['weight_rule']}")
