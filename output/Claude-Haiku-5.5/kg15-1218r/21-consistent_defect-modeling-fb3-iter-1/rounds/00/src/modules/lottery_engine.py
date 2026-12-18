"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without any user input.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    Prize dict keys: "name", "quantity", "weight_rule" ("equal" | "score" | "tenure"),
    "allow_duplicate" (bool).

    Pool rules:
      - Prizes are drawn in the given order.
      - Winners stay in the employee pool. A prize with allow_duplicate=True lets any employee
        (including earlier winners) be drawn. A prize with allow_duplicate=False excludes the
        employees who already won an earlier prize.
      - If the candidates are insufficient for a prize, that prize's draw is terminated
        (an empty list is stored for it) and the next prize is processed.
    """

    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        results = {}
        winner_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize.get("weight_rule", "equal")
            allow_duplicate = bool(prize.get("allow_duplicate", False))

            print("Drawing {} ({}/{})...".format(name, position, total))

            if allow_duplicate:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in winner_ids]

            weights = self.compute_weights(candidates, rule)
            available = sum(1 for weight in weights if weight > 0)
            if quantity <= 0 or available < quantity:
                print("Not enough candidates for {}: {} required, {} available. "
                      "The draw for this prize is terminated.".format(name, quantity, available))
                results[name] = []
                continue

            selected = self._timed_sample(candidates, weights, quantity)
            results[name] = selected
            winner_ids.update(winner["employee_id"] for winner in selected)

        return results

    def _timed_sample(self, items, weights, quantity):
        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        notice.daemon = True
        notice.start()
        try:
            return self._weighted_sample(items, weights, quantity)
        finally:
            notice.cancel()

    def _weighted_sample(self, items, weights, quantity):
        """A-Res: key = u^(1/w) for each item; keep the k items with the largest keys.

        Computed in log form, key = ln(u) / w, which preserves the ordering and is numerically stable.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = self.rng.random()
            while u <= 0.0:
                u = self.rng.random()
            keyed.append((math.log(u) / weight, index))
        keyed.sort(reverse=True)
        return [items[index] for _, index in keyed[:quantity]]

    @staticmethod
    def compute_weights(employees, rule):
        """Return the raw weight of each employee for the given rule.

        Normalised, the weight of an employee is metric / total metric, i.e. the
        probability of being selected as the sole winner in a single draw.
        - "equal": 1 for everyone.
        - "score": 1 / (participation points + 1), inversely proportional to points.
        - "tenure": length of employment in months (employees with 0 months cannot be drawn).
        """
        if rule == "equal":
            return [1.0 for _ in employees]
        if rule == "score":
            return [1.0 / (max(employee["score"], 0) + 1) for employee in employees]
        if rule == "tenure":
            return [float(max(employee["tenure"], 0)) for employee in employees]
        raise ValueError("Unknown weight rule: {}".format(rule))
