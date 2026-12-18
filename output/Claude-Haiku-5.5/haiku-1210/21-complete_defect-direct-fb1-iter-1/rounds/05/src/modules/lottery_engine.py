"""Weighted lottery engine based on the A-Res algorithm.

A-Res (Efraimidis & Spirakis) assigns each candidate i with weight w_i a key
k_i = u_i ** (1 / w_i), where u_i is uniform in (0, 1). The k candidates with
the largest keys form a weighted random sample without replacement.
Keys are compared in log space (log(u_i) / w_i) to avoid floating-point
underflow; the ordering is identical.

Weights:
  equal  -> every employee has weight 1
  score  -> weight = participation points
  tenure -> weight = length of employment (months)
Normalised weights (individual / total) give the same selection probabilities,
so raw metric values are used directly.

Candidates with weight <= 0 are selected only when there are not enough
positive-weight candidates to fill the prize; they are then chosen uniformly at
random among themselves. The prize is terminated only when the candidate pool
itself is smaller than the prize quantity.

Repeat-win rule: after a prize is drawn, if that prize does not allow repeated
wins, its winners are removed from the candidate pool for all subsequent prizes.
Winners of prizes that allow repeated wins stay in the pool.
"""

import heapq
import math
import operator
import random
import threading
import time

WAIT_THRESHOLD_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    def __init__(self):
        self._weight_functions = {
            "equal": lambda employee: 1.0,
            "score": lambda employee: float(employee["score"]),
            "tenure": lambda employee: float(employee["tenure"]),
        }

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule", "allow_duplicate".

        Returns a dict mapping prize name -> list of winning employee dicts.
        A prize whose candidate pool is too small is terminated: it maps to an
        empty list and a prompt is printed; later prizes still run.
        """
        results = {}
        removed_ids = set()  # winners of prizes that disallow repeat wins
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                emp for emp in employees if emp["employee_id"] not in removed_ids
            ]

            winners = self._draw_prize(candidates, prize)
            if len(winners) < quantity:
                print(
                    f"[提示] 奖项“{name}”候选人不足（需要 {quantity} 人，可抽取 {len(winners)} 人），"
                    f"本奖项抽奖已终止。"
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                for winner in winners:
                    removed_ids.add(winner["employee_id"])

        print("All prizes have been drawn.")
        return results

    # ------------------------------------------------------------ internals
    def _weight_for(self, weight_rule):
        try:
            return self._weight_functions[weight_rule]
        except KeyError:
            raise ValueError(f"Unknown weight rule: {weight_rule}") from None

    def _draw_prize(self, candidates, prize):
        weight_fn = self._weight_for(prize["weight_rule"])
        quantity = prize["quantity"]
        if not candidates or quantity <= 0:
            return []

        shown = threading.Event()

        def announce_wait():
            if not shown.is_set():
                shown.set()
                print(WAIT_MESSAGE)

        timer = threading.Timer(WAIT_THRESHOLD_SECONDS, announce_wait)
        timer.daemon = True
        start = time.time()
        timer.start()
        try:
            winners = self._a_res_sample(candidates, weight_fn, quantity)
        finally:
            timer.cancel()
        elapsed = time.time() - start
        if elapsed > WAIT_THRESHOLD_SECONDS and not shown.is_set():
            shown.set()
            print(WAIT_MESSAGE)
        return winners

    def _a_res_sample(self, candidates, weight_fn, k):
        positive = []
        zero_weight = []
        for employee in candidates:
            weight = weight_fn(employee)
            if weight > 0:
                u = random.random()
                while u <= 0.0:
                    u = random.random()
                # Larger key means higher priority: log(u)/w is closest to 0 for
                # the largest A-Res keys u ** (1/w).
                positive.append(((1, math.log(u) / weight), employee))
            else:
                zero_weight.append(employee)

        keyed = positive
        if len(positive) < k:
            # Fill the remaining slots uniformly from zero-weight candidates.
            for employee in zero_weight:
                keyed.append(((0, random.random()), employee))

        top = heapq.nlargest(k, keyed, key=operator.itemgetter(0))
        return [employee for _, employee in top]
