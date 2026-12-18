"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


ORDINALS = ["First", "Second", "Third", "Fourth", "Fifth"]
WAIT_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule ('equal'|'score'|'tenure'),
                allow_duplicate (bool).

        Returns dict mapping prize name -> list of winner employee dicts.
        If a prize does not allow repeated wins, its winners are removed from the
        candidate pool for all subsequent prizes. Employees with zero weight can never
        be selected. Prizes with insufficient candidates are terminated (empty list)
        and a prompt is printed.
        """
        results = {}
        removed_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes):
            ordinal = self._ordinal(index)
            prize_name = prize["name"]
            quantity = int(prize["quantity"])
            weight_rule = prize["weight_rule"]
            print(f"Drawing {ordinal} ({index + 1}/{total})...")

            weighted = []
            for emp in employees:
                if emp["employee_id"] in removed_ids:
                    continue
                weight = self._weight(emp, weight_rule)
                if weight > 0:
                    weighted.append((emp, weight))

            if quantity <= 0 or len(weighted) < quantity:
                print(
                    f"Prize '{prize_name}': not enough candidates "
                    f"({len(weighted)} available, {quantity} required). "
                    f"Draw terminated for this prize."
                )
                results[prize_name] = []
                continue

            winners = self._draw(weighted, quantity)
            results[prize_name] = winners

            if not prize.get("allow_duplicate", False):
                removed_ids.update(w["employee_id"] for w in winners)

        return results

    @staticmethod
    def _ordinal(index):
        if index < len(ORDINALS):
            return f"{ORDINALS[index]} Prize"
        return f"Prize #{index + 1}"

    def _draw(self, weighted, quantity):
        """A-Res weighted sampling without replacement.

        weighted: list of (employee, weight) with weight > 0.
        """
        timer = threading.Timer(WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for position, (emp, weight) in enumerate(weighted):
                u = random.random()  # uniform in [0, 1)
                # A-Res key k = u^(1/w); compared in the log domain (log k = log(u) / w)
                # to avoid numerical underflow. Larger key = higher priority.
                if u <= 0.0:
                    key = float("-inf")
                else:
                    key = math.log(u) / weight
                keyed.append((key, -position, emp))
            keyed.sort(key=lambda item: (item[0], item[1]), reverse=True)
            return [dict(item[2]) for item in keyed[:quantity]]
        finally:
            timer.cancel()

    @staticmethod
    def _weight(emp, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            # Inversely proportional to participation points (points clamped to >= 1).
            return 1.0 / max(float(emp["score"]), 1.0)
        if weight_rule == "tenure":
            # Proportional to length of employment; zero tenure gives zero weight.
            return max(float(emp["tenure"]), 0.0)
        raise ValueError(f"Unknown weight rule: {weight_rule}")
