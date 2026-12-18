"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则: {weight_rule}")

    def _a_res_select(self, candidates, quantity, weight_rule):
        """
        Algorithm A-Res: key_i = u_i^(1/w_i), keep the top-k keys.
        Computed in log space as log(u_i)/w_i for numerical stability.
        """
        keyed = []
        for emp in candidates:
            w = self._weight(emp, weight_rule)
            if w <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / w
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]

    def _run_with_wait_notice(self, func):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in order.
        Returns dict: prize name -> list of winning employee dicts.
        """
        results = {}
        pool = list(employees)
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            weight_rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({index}/{total})...")
            eligible = [e for e in pool if self._weight(e, weight_rule) > 0]
            if len(eligible) < quantity:
                print(f"Warning: not enough candidates for '{name}' "
                      f"(required {quantity}, available {len(eligible)}). "
                      f"Draw terminated for this prize.")
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                lambda: self._a_res_select(eligible, quantity, weight_rule)
            )
            results[name] = winners

            if not allow_duplicate:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]
        return results
