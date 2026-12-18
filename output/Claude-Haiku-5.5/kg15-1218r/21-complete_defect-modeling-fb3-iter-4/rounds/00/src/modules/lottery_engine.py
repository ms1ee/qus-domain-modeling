"""Weighted random draw engine based on the A-Res algorithm.

A-Res (Efraimidis & Spirakis): for each candidate with weight w, draw u ~ U(0,1)
and compute key = u ** (1 / w). The k candidates with the largest keys form a
weighted random sample without replacement. Working with log(u) / w preserves
the same ordering and avoids numerical underflow. Normalising weights to
individual / total does not change the ordering, so the sampling distribution
matches the weight formula given in the PRD.
"""
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_MESSAGE_THRESHOLD_SECONDS = 3.0


def _weight_of(employee, weight_rule):
    if weight_rule == "equal":
        return 1.0
    if weight_rule == "score":
        return float(employee["score"])
    if weight_rule == "tenure":
        return float(employee["tenure"])
    raise ValueError(f"未知的加权规则：{weight_rule}")


class LotteryEngine:
    """Runs lottery draws without user input."""

    def __init__(self, rng=None, wait_threshold=WAIT_MESSAGE_THRESHOLD_SECONDS):
        self._rng = rng if rng is not None else random.Random()
        self.wait_threshold = wait_threshold

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts.

        Rules:
        - A prize with allow_duplicate=False excludes everyone who has already won any prize.
        - A prize with allow_duplicate=True excludes only people who won a previous
          prize with allow_duplicate=False.
        - If there are not enough candidates, the prize draw is terminated with an empty list.
        """
        names = [prize["name"] for prize in prizes]
        if len(set(names)) != len(names):
            raise ValueError("奖项名称必须唯一")

        results = {}
        winners_all = set()
        locked = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError(f"奖项“{name}”的数量必须为正整数")
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            weight_rule = prize["weight_rule"]

            print(f"Drawing {name} ({position}/{total})...")

            excluded = locked if allow_duplicate else winners_all
            weighted = []
            for employee in employees:
                if employee["employee_id"] in excluded:
                    continue
                weight = _weight_of(employee, weight_rule)
                if weight > 0:
                    weighted.append((employee, weight))

            if len(weighted) < quantity:
                print(
                    f"Insufficient candidates for {name}: need {quantity}, "
                    f"only {len(weighted)} available. Draw terminated."
                )
                results[name] = []
                continue

            winners = self._weighted_sample(weighted, quantity)
            results[name] = winners
            for winner in winners:
                winners_all.add(winner["employee_id"])
                if not allow_duplicate:
                    locked.add(winner["employee_id"])
            print(f"{name}: {len(winners)} winner(s) drawn.")

        return results

    def _weighted_sample(self, weighted, quantity):
        """Select `quantity` candidates using A-Res keys."""
        timer = threading.Timer(
            self.wait_threshold, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee, weight in weighted:
                u = self._rng.random()
                while u <= 0.0:
                    u = self._rng.random()
                keyed.append((math.log(u) / weight, employee))
            keyed.sort(key=lambda item: item[0], reverse=True)
            chosen = [employee for _, employee in keyed[:quantity]]
        finally:
            timer.cancel()
        return chosen
