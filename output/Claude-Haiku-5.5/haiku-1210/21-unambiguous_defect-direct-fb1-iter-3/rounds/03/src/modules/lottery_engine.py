"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import heapq
import math
import operator
import random
import threading
import time


WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the draw for all prizes in order and returns the winners."""

    WAIT_NOTICE_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self):
        self._rng = random.SystemRandom()
        self.messages = []

    def execute_lottery(self, employees, prizes):
        """Run the draw without user input.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns a dict mapping prize name to the list of winning employees.

        Repeated-win rules:
        - A person can win at most once within a single prize.
        - Winners of a prize with allow_duplicate == False are removed from the
          candidate pool of all subsequent prizes.
        - A prize with allow_duplicate == False never admits anyone who has already
          won an earlier prize.
        If a prize does not have enough eligible candidates, its draw is terminated
        and it receives an empty list.
        """
        self.messages = []
        results = {}
        blocked_ids = set()   # winners of no-repeat prizes: excluded from all later prizes
        winner_ids = set()    # everyone who has won any earlier prize
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])
            if rule not in WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")
            if quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")

            print(f"Drawing {name} ({index}/{total})...")

            excluded = set(blocked_ids)
            if not allow_duplicate:
                excluded |= winner_ids

            candidates = [
                (employee, self._weight(employee, rule))
                for employee in employees
                if employee["employee_id"] not in excluded
            ]
            candidates = [(e, w) for e, w in candidates if w > 0]

            if len(candidates) < quantity:
                message = (
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. Draw for this prize terminated."
                )
                print(message)
                self.messages.append(message)
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                lambda c=candidates, q=quantity: self._weighted_sample(c, q)
            )
            results[name] = winners

            won_ids = {w["employee_id"] for w in winners}
            winner_ids |= won_ids
            if not allow_duplicate:
                blocked_ids |= won_ids

        return results

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, candidates, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Computed in log space as log(u_i) / w_i for numerical stability. Normalising
        the weights (w_i / total) does not change the selected set.
        """
        keyed = []
        for employee, weight in candidates:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))
        top = heapq.nlargest(k, keyed, key=operator.itemgetter(0))
        return [employee for _, employee in top]

    def _run_with_wait_notice(self, func):
        """Run func; show the wait message once if the draw takes longer than 3 seconds.

        The message is shown either by a background timer while the draw is still
        running, or after the draw if its measured elapsed time exceeds the limit.
        """
        lock = threading.Lock()
        notified = [False]

        def notify():
            with lock:
                if not notified[0]:
                    notified[0] = True
                    print(self.WAIT_MESSAGE)

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, notify)
        timer.daemon = True
        start = time.time()
        timer.start()
        try:
            result = func()
        finally:
            timer.cancel()
        elapsed = time.time() - start
        if elapsed > self.WAIT_NOTICE_SECONDS:
            notify()
        return result
