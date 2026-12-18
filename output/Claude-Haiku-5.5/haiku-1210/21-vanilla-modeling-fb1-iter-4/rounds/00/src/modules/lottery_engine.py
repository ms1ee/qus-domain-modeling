"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Employee dict keys: name, employee_id, score, tenure.
    Prize dict keys: name, quantity, weight_rule ("equal" | "score" | "tenure"), allow_duplicate.
    """

    ALGORITHM = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.algorithm = self.ALGORITHM
        self.started_at = None
        self.completed_at = None
        # SystemRandom draws from the OS entropy source, suitable for lottery fairness.
        self._rng = random.SystemRandom()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        Returns an ordered dict {prize name: list of winning employee dicts}.
        Winners of prizes with allow_duplicate == False are removed from the pool for later prizes.
        If a prize cannot be filled, its draw is terminated and it receives an empty list.
        """
        self.started_at = datetime.now()
        self.completed_at = None
        results = {}
        excluded_ids = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            rule = prize["weight_rule"]
            quantity = int(prize["quantity"])
            if rule not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({position}/{total_prizes})...")
            pool = [e for e in employees if e["employee_id"] not in excluded_ids]

            waiting_notice = threading.Timer(
                self.WAIT_NOTICE_SECONDS, print, args=("Drawing, please wait...",)
            )
            waiting_notice.daemon = True
            waiting_notice.start()
            try:
                winners = self._select_winners(pool, quantity, rule)
            finally:
                waiting_notice.cancel()

            if winners is None:
                eligible = sum(1 for e in pool if self._metric(e, rule) > 0)
                print(
                    f"Not enough candidates for {name}: {quantity} needed, "
                    f"{eligible} eligible. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)
            print(f"{name} drawn: {len(winners)} winner(s).")

        self.completed_at = datetime.now()
        print("Draw completed.")
        return results

    @staticmethod
    def _metric(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _select_winners(self, pool, quantity, rule):
        """A-Res weighted sampling without replacement.

        Each candidate i with normalized weight w_i = metric_i / total_metric receives key
        u_i ** (1 / w_i) with u_i ~ U(0,1); the candidates with the largest keys are selected.
        The logarithm log(u_i) / w_i is used for numerical stability (same ordering).
        Returns None when there are fewer eligible candidates (positive weight) than requested.
        """
        eligible = [(e, self._metric(e, rule)) for e in pool]
        eligible = [(e, m) for e, m in eligible if m > 0]
        if quantity <= 0 or len(eligible) < quantity:
            return None

        total_metric = sum(m for _, m in eligible)
        keyed = []
        for employee, metric in eligible:
            weight = metric / total_metric
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]
