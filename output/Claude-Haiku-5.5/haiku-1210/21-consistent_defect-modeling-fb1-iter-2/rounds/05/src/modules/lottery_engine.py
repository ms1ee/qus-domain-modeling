"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import datetime
import math
import random
import threading
import time

WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
MIN_WEIGHT = 1e-12
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Algorithm: Efraimidis-Spirakis A-Res weighted sampling without replacement.
    For each candidate a key = u^(1/w) (u uniform in (0, 1]) is computed and
    the candidates with the largest keys are selected. Keys are computed as
    log(u) / w, which preserves the ordering and avoids numerical underflow.
    """

    ALGORITHM_NAME = "A-Res"

    def __init__(self):
        self.algorithm = self.ALGORITHM_NAME
        self.executed_at = None
        self.remaining_candidates = 0

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).
        Returns a dict mapping prize name to the list of winning employee dicts,
        in prize order. A prize without enough candidates is skipped (empty list).
        """
        self._validate(employees, prizes)
        results = {}
        winner_indices = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                index for index in range(len(employees))
                if allow_duplicate or index not in winner_indices
            ]
            if len(candidates) < quantity:
                print(f"Warning: not enough candidates for '{name}' "
                      f"(required {quantity}, available {len(candidates)}). "
                      f"The draw for this prize is terminated.")
                results[name] = []
                continue

            selected = self._run_with_wait_notice(
                lambda: self._a_res_sample(employees, candidates, quantity, rule)
            )
            results[name] = [employees[index] for index in selected]
            winner_indices.update(selected)
            self.remaining_candidates = len(employees) - len(winner_indices)

        self.executed_at = datetime.datetime.now()
        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate(employees, prizes):
        if not isinstance(employees, list):
            raise ValueError("employees must be a list")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("prize name is required")
            if name in names:
                raise ValueError(f"duplicate prize name: {name}")
            names.add(name)
            if int(prize.get("quantity", 0)) <= 0:
                raise ValueError(f"quantity must be positive: {name}")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight rule for prize: {name}")

    @staticmethod
    def _run_with_wait_notice(func):
        """Show a waiting message if the draw takes longer than the threshold.

        The message is shown by a timer while the draw is still running, and
        also after the draw if the elapsed time exceeded the threshold but the
        timer had not fired yet.
        """
        notice_shown = {"value": False}

        def notify():
            if not notice_shown["value"]:
                notice_shown["value"] = True
                print(WAIT_MESSAGE)

        timer = threading.Timer(WAIT_NOTICE_SECONDS, notify)
        timer.daemon = True
        start = time.monotonic()
        timer.start()
        try:
            result = func()
        finally:
            timer.cancel()
        elapsed = time.monotonic() - start
        if elapsed > WAIT_NOTICE_SECONDS:
            notify()
        return result

    @staticmethod
    def _raw_weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return 1.0 / max(int(employee["score"]), 1)
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"unknown weight rule: {rule}")

    def _normalized_weights(self, employees, candidates, rule):
        raw = [self._raw_weight(employees[i], rule) for i in candidates]
        total = sum(raw)
        if total <= 0:
            # All metric values are zero: fall back to uniform weighting.
            return [1.0 / len(candidates)] * len(candidates)
        return [w / total for w in raw]

    def _a_res_sample(self, employees, candidates, quantity, rule):
        """Select `quantity` candidate indices using A-Res weighted sampling."""
        weights = self._normalized_weights(employees, candidates, rule)
        keyed = []
        for index, weight in zip(candidates, weights):
            w = max(weight, MIN_WEIGHT)
            u = 1.0 - random.random()          # uniform in (0, 1]
            key = math.log(u) / w              # monotonic transform of u^(1/w)
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]
