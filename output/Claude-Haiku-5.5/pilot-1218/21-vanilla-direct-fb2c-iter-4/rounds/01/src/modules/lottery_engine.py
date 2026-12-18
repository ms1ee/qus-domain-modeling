"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import heapq
import math
import random
import threading


WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs prize draws in order using the A-Res weighted reservoir sampling algorithm."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Run the draw without user input.
        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict mapping prize name -> list of winning employee dicts (in prize order).
        """
        self._validate_prizes(prizes)
        results = {}
        drawn_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            winners = self._run_with_wait_notice(self._draw_prize, employees, prize, drawn_ids)
            if winners is None:
                print(f"Not enough candidates for {name}. The draw for this prize has been terminated.")
                results[name] = []
                continue
            results[name] = winners
            drawn_ids.update(w["employee_id"] for w in winners)

        return results

    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    def _draw_prize(self, employees, prize, drawn_ids):
        """Return the list of winners for one prize, or None if candidates are insufficient."""
        quantity = prize["quantity"]
        allow_duplicate = prize["allow_duplicate"]
        rule = prize["weight_rule"]

        # Winners of earlier prizes are removed from the pool when repeats are not allowed.
        candidates = [e for e in employees if allow_duplicate or e["employee_id"] not in drawn_ids]
        if len(candidates) < quantity:
            return None

        raw_weights = [self._raw_weight(e, rule) for e in candidates]
        total_weight = sum(raw_weights)
        if total_weight <= 0:
            return None

        keyed = []
        for index, (employee, raw) in enumerate(zip(candidates, raw_weights)):
            if raw <= 0:
                continue
            normalized = raw / total_weight  # individual weight = individual metric / total metric
            # A-Res: key = u^(1/w) with u ~ U(0,1]; ordering is equivalent to maximizing log(u)/w.
            u_value = 1.0 - self._rng.random()
            key = math.log(u_value) / normalized
            keyed.append((key, index, employee))

        if len(keyed) < quantity:
            return None

        selected = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [item[2] for item in selected]

    def _raw_weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
