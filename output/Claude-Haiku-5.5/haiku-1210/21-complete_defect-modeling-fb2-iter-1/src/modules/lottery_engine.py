import math
import random
import threading
from datetime import datetime


ORDINAL_NAMES = {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth"}


class LotteryEngine:
    """Runs weighted random sampling draws using the A-Res algorithm."""

    ALGORITHM = "A-Res"
    SLOW_DRAW_SECONDS = 3.0

    def __init__(self):
        self.algorithm = self.ALGORITHM
        self.started_at = None
        self.completed_at = None
        self.status = "idle"

    def execute_lottery(self, employees, prizes):
        """Run the draw without user input.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns a dict mapping prize name -> list of winning employee dicts,
        in draw order.
        """
        self.started_at = datetime.now()
        self.completed_at = None
        self.status = "running"
        results = {}
        ineligible_ids = set()
        total = len(prizes)

        try:
            for index, prize in enumerate(prizes, start=1):
                name = prize["name"]
                quantity = prize["quantity"]
                rule = prize["weight_rule"]

                print(f"Drawing {name} ({index}/{total})...")

                candidates = [
                    employee for employee in employees
                    if employee["employee_id"] not in ineligible_ids
                ]

                winners = self._draw_prize(candidates, quantity, rule)
                if winners is None:
                    print(f"Warning: not enough eligible candidates for '{name}' "
                          f"(needed {quantity}). The draw for this prize is terminated.")
                    results[name] = []
                    continue

                results[name] = winners

                # Winners of a prize that does not allow repeats are removed from
                # the candidate pool for all subsequent prizes.
                if not prize["allow_duplicate"]:
                    ineligible_ids.update(winner["employee_id"] for winner in winners)

            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        finally:
            self.completed_at = datetime.now()

        return results

    def _draw_prize(self, candidates, quantity, rule):
        """Return the list of winners, or None if there are not enough candidates."""
        if rule not in ("equal", "score", "tenure"):
            raise ValueError(f"Unknown weight rule: {rule}")
        if quantity <= 0:
            return []

        raw_metrics = [self._metric(employee, rule) for employee in candidates]
        total_metric = sum(raw_metrics)

        weighted_items = []
        for employee, metric in zip(candidates, raw_metrics):
            if total_metric > 0:
                weight = metric / total_metric  # individual weight = metric / total metric
            else:
                weight = 0.0
            if weight > 0:
                weighted_items.append((weight, employee))

        if len(weighted_items) < quantity:
            return None

        timer = threading.Timer(self.SLOW_DRAW_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            winners = self._a_res_sample(weighted_items, quantity)
        finally:
            timer.cancel()
        return winners

    def _a_res_sample(self, weighted_items, k):
        """A-Res: key_i = u_i ** (1 / w_i) with u_i ~ U(0, 1]; keep the k largest keys.

        The logarithm log(u_i) / w_i is used instead, which is monotonic with the key
        and avoids numerical underflow. The module-level random functions are used so
        that random.seed() controls the draw.
        """
        keyed = []
        for weight, employee in weighted_items:
            u = 1.0 - random.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]

    @staticmethod
    def _metric(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")
