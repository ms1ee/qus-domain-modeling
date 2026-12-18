"""Weighted random sampling draw engine based on the A-Res algorithm.

A-Res (Efraimidis and Spirakis) assigns each candidate i with weight w_i a key
k_i = u_i ** (1 / w_i), where u_i is uniform in (0, 1]. Selecting the m candidates
with the largest keys yields a weighted random sample without replacement.
Computing log(k_i) = log(u_i) / w_i gives the same ordering and avoids underflow.

Individual weights are proportional to the metric values (points or tenure), so
the normalized weight metric_i / total_metric yields the same selection
probabilities as the unnormalized metric.
"""

import heapq
import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
WEIGHT_RULES = ("equal", "score", "tenure")
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")


class LotteryEngine:
    """Executes lottery draws without any user input."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize with insufficient eligible candidates gets an empty list.
        Within a single prize nobody wins twice. If a prize disallows repeated wins,
        anyone who already won an earlier prize is excluded from it.
        """
        employees = list(employees or [])
        prizes = list(prizes or [])
        results = {}
        won_ids = set()
        total = len(prizes)

        for index, raw_prize in enumerate(prizes, start=1):
            prize = self._normalize_prize(raw_prize)
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            notice = threading.Timer(
                WAIT_NOTICE_SECONDS, print, args=("Drawing, please wait...",)
            )
            notice.daemon = True
            notice.start()
            try:
                winners = self._draw_prize(employees, prize, won_ids)
            finally:
                notice.cancel()

            if winners is None:
                print(
                    f"Not enough eligible candidates for {name}. "
                    "The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            won_ids.update(winner["employee_id"] for winner in winners)
            print(f"{name} draw completed: {len(winners)} winner(s).")

        return results

    def _draw_prize(self, employees, prize, won_ids):
        """Return the selected employees, or None if candidates are insufficient."""
        quantity = prize["quantity"]
        if quantity <= 0:
            return None
        rule = prize["weight_rule"]
        allow_duplicate = prize["allow_duplicate"]

        candidates = []
        for emp in employees:
            if not allow_duplicate and emp.get("employee_id") in won_ids:
                continue
            weight = self._weight(emp, rule)
            if weight > 0:
                candidates.append((emp, weight))

        if len(candidates) < quantity:
            return None

        keyed = []
        for emp, weight in candidates:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, emp))

        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [emp for _, emp in top]

    @staticmethod
    def _weight(emp, rule):
        if rule == "score":
            return float(_number(emp.get("score")))
        if rule == "tenure":
            return float(_number(emp.get("tenure")))
        return 1.0

    @staticmethod
    def _normalize_prize(prize):
        """Fill in defaults for missing or invalid prize fields."""
        name = str(prize.get("name", ""))
        quantity = prize.get("quantity", 0)
        if isinstance(quantity, bool):
            quantity = 0
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            quantity = 0
        rule = prize.get("weight_rule", "equal")
        if rule not in WEIGHT_RULES:
            rule = "equal"
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": bool(prize.get("allow_duplicate", False)),
        }


def _number(value):
    """Convert a metric value to a number, treating invalid values as 0."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return value
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0
