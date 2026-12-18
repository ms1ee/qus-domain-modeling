"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input.

    Employee dict keys: name, employee_id, score (participation points), tenure (months).
    Prize dict keys: name, quantity, weight_rule ("equal" | "score" | "tenure"), allow_duplicate (bool).

    Eligibility rule: a person who wins a prize whose allow_duplicate is False is removed
    from the candidate pool of all subsequent prizes. Within a single prize, winners are
    always distinct people (sampling without replacement).
    """

    def __init__(self, seed=None, wait_notice_seconds=WAIT_NOTICE_SECONDS, output=print):
        self._rng = random.Random(seed)
        self._wait_notice_seconds = wait_notice_seconds
        self._output = output
        self.completed = False

    def execute_lottery(self, employees, prizes):
        """Execute draws in prize order and return {prize name: [winner employee dicts]}."""
        self._validate_prizes(prizes)
        self.completed = False
        results = {}
        barred_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            self._output(f"Drawing {name} ({position}/{total})...")
            candidates = [e for e in employees if e["employee_id"] not in barred_ids]
            winners = self._draw_prize(candidates, prize)
            if winners is None:
                self._output(f"Not enough eligible candidates for {name}. The draw for this prize is terminated.")
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                barred_ids.update(w["employee_id"] for w in winners)

        self.completed = True
        return results

    def _draw_prize(self, candidates, prize):
        """Return the winners for one prize, or None if the draw cannot be completed."""
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        timer = threading.Timer(self._wait_notice_seconds, self._output,
                                args=("Drawing, please wait...",))
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee in candidates:
                weight = self._weight(employee, rule)
                if weight <= 0:
                    continue
                u = self._rng.random()
                while u <= 0.0:
                    u = self._rng.random()
                # A-Res key = u ** (1 / w). Using log(u) / w is a monotone transform,
                # so the ordering is identical and avoids numerical underflow.
                keyed.append((math.log(u) / weight, employee))

            if len(keyed) < quantity:
                return None

            keyed.sort(key=lambda item: item[0], reverse=True)
            return [dict(employee) for _, employee in keyed[:quantity]]
        finally:
            timer.cancel()

    @staticmethod
    def _weight(employee, rule):
        """Raw weight. Normalisation (metric / total metric) does not change A-Res ordering."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    @staticmethod
    def _validate_prizes(prizes):
        if not isinstance(prizes, (list, tuple)) or not (1 <= len(prizes) <= MAX_PRIZES):
            raise ValueError(f"Prizes must be a list of 1 to {MAX_PRIZES} prizes.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Prize '{name}' quantity must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}' allow_duplicate must be a boolean.")
