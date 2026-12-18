"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes prize draws in order without user interaction."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: ordered list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.

        Returns an ordered dict {prize name: list of winning employee dicts}.
        A prize that cannot be filled is terminated and maps to an empty list.
        """
        results = {}
        pool = list(employees)
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            winners = self._run_with_wait_notice(pool, prize["quantity"], prize["weight_rule"])
            if winners is None:
                print(
                    f"Not enough candidates left for {name} "
                    f"(need {prize['quantity']}). Draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    def _validate_prize(self, prize):
        if not isinstance(prize.get("quantity"), int) or prize["quantity"] <= 0:
            raise ValueError(f"Prize '{prize.get('name')}' quantity must be a positive integer.")
        if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
            raise ValueError(f"Prize '{prize.get('name')}' has an invalid weight rule.")

    def _run_with_wait_notice(self, pool, quantity, weight_rule):
        done = threading.Event()

        def notify():
            if not done.wait(self.WAIT_NOTICE_SECONDS):
                print("Drawing, please wait...", flush=True)

        watcher = threading.Thread(target=notify, daemon=True)
        watcher.start()
        try:
            return self._weighted_sample(pool, quantity, weight_rule)
        finally:
            done.set()
            watcher.join()

    def _weight(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, candidates, quantity, weight_rule):
        """A-Res: key = u^(1/w), keep the top-k keys. Computed in log space
        as log(u)/w to avoid numerical underflow. Returns None if there are
        not enough candidates with positive weight."""
        keyed = []
        for employee in candidates:
            weight = self._weight(employee, weight_rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]
