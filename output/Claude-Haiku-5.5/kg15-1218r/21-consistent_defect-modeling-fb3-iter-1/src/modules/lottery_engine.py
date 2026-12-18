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
        """rng may be None (the random module, honouring random.seed), an int seed,
        or any object providing a random() method returning floats in [0, 1)."""
        if rng is None:
            self.rng = random
        elif isinstance(rng, int) and not isinstance(rng, bool):
            self.rng = random.Random(rng)
        else:
            self.rng = rng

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
        """A-Res weighted random sampling without replacement.

        For every candidate i one uniform value u_i is drawn and the key is
        u_i ** (1 / w_i), i.e. ln(u_i) / w_i in log form (same ordering, numerically stable).
        The `quantity` candidates with the largest keys are selected.
        Candidates with zero weight are never selected.
        """
        if quantity <= 0:
            return []
        keyed = []
        for index, weight in enumerate(weights):
            u = self.rng.random()
            if weight <= 0:
                continue
            if u <= 0.0:
                u = 5e-324  # smallest positive float, avoids log(0)
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda pair: (-pair[0], pair[1]))
        return [items[index] for _, index in keyed[:quantity]]

    @staticmethod
    def compute_weights(employees, rule):
        """Return the normalized weight of each employee for the given rule.

        Individual weight = individual metric value / total metric value, so the weights sum to 1
        (when at least one employee has a positive metric).
        - "equal": metric 1 for everyone.
        - "score": metric 1 / max(participation points, 1), inversely proportional to points.
        - "tenure": metric = length of employment in months (0 months means weight 0).
        """
        if rule == "equal":
            metrics = [1.0 for _ in employees]
        elif rule == "score":
            metrics = [1.0 / max(employee["score"], 1) for employee in employees]
        elif rule == "tenure":
            metrics = [float(max(employee["tenure"], 0)) for employee in employees]
        else:
            raise ValueError("Unknown weight rule: {}".format(rule))

        total = sum(metrics)
        if total <= 0:
            return [0.0 for _ in metrics]
        return [metric / total for metric in metrics]
