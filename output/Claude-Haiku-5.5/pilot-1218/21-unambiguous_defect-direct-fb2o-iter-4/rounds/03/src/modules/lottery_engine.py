"""Weighted random draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs lottery draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict {prize name: [winning employee dicts]}.
        """
        results = {}
        excluded = set()     # employee IDs that can no longer win (won a no-repeat prize)
        all_winners = set()  # employee IDs that have won any prize
        total = len(prizes)

        for idx, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_dup = bool(prize["allow_duplicate"])
            print(f"Drawing {name} ({idx}/{total})...")

            candidates = []
            for emp in employees:
                eid = emp["employee_id"]
                if eid in excluded:
                    continue
                if not allow_dup and eid in all_winners:
                    continue
                candidates.append(emp)

            if quantity <= 0 or len(candidates) < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"available {len(candidates)}. Draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                lambda c=candidates, r=prize["weight_rule"], q=quantity: self._draw_group(c, r, q))
            results[name] = [dict(w) for w in winners]

            for w in winners:
                eid = w["employee_id"]
                all_winners.add(eid)
                if not allow_dup:
                    excluded.add(eid)

        return results

    def _run_with_wait_notice(self, func):
        """Run a draw; show a waiting message if it takes longer than the threshold."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print(self.WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    def _weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则: {rule}")

    def _draw_group(self, candidates, rule, quantity):
        """A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) (u uniform in (0,1)); computed in log space as
        log(u)/w for numerical stability. The top-`quantity` keys are selected.
        Items with zero weight are only chosen (uniformly) if positive-weight items
        are insufficient.
        """
        keyed = []
        zero_weight = []
        for emp in candidates:
            w = self._weight(emp, rule)
            if w > 0:
                u = self._rng.random()
                while u <= 0.0:
                    u = self._rng.random()
                key = math.log(u) / w
                keyed.append((key, emp))
            else:
                zero_weight.append(emp)

        keyed.sort(key=lambda item: item[0], reverse=True)
        chosen = [emp for _, emp in keyed[:quantity]]
        shortfall = quantity - len(chosen)
        if shortfall > 0:
            chosen.extend(self._rng.sample(zero_weight, shortfall))
        return chosen
