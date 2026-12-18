"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self):
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """
        Draw winners for each prize in order.

        Returns a dict mapping prize name -> list of winning employee dicts.
        Winners of prizes with allow_duplicate == False are removed from the
        candidate pool for subsequent prizes. If a prize lacks enough candidates,
        its draw is terminated, an empty list is stored and a warning is recorded.
        """
        self.warnings = []
        results = {}
        ineligible_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({index}/{total})...")

            pool = [e for e in employees if e["employee_id"] not in ineligible_ids]
            candidates = []
            for employee in pool:
                weight = self._weight(employee, rule)
                if weight > 0:
                    candidates.append((employee, weight))

            if len(candidates) < quantity:
                message = (
                    f"Insufficient candidates for {name}: required {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated."
                )
                print(message)
                self.warnings.append(message)
                results[name] = []
                continue

            timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, print, args=(self.WAIT_MESSAGE,))
            timer.daemon = True
            timer.start()
            try:
                winners = self._a_res_sample(candidates, quantity)
            finally:
                timer.cancel()

            results[name] = winners
            if not prize["allow_duplicate"]:
                ineligible_ids.update(w["employee_id"] for w in winners)

        return results

    @staticmethod
    def _weight(employee, rule):
        """Return the raw (unnormalized) weight of an employee under a rule.

        Normalization (individual metric / total metric) does not change the
        sampling distribution, so raw metric values are used directly.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则：{rule}")

    @staticmethod
    def _a_res_sample(candidates, quantity):
        """
        Algorithm A-Res: assign key = u^(1/w) with u ~ U(0,1), and keep the
        `quantity` items with the largest keys. Computed in log space for
        numerical stability: log(key) = log(u) / w.
        """
        keyed = []
        for employee, weight in candidates:
            u = random.random()
            while u <= 0.0:
                u = random.random()
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]
