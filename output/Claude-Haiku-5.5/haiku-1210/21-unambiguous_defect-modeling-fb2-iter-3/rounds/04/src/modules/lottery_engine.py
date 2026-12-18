"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading
from datetime import datetime

WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5
SLOW_DRAW_SECONDS = 3.0
_SMALLEST_POSITIVE = 5e-324


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Weighted sampling uses the A-Res algorithm (Efraimidis & Spirakis): each
    eligible item gets key = u ** (1 / w) with u uniform in (0, 1); the k items
    with the largest keys are selected. Keys are evaluated in log form
    (log(u) / w), which gives the same ordering without numeric underflow.
    Individual weights are proportional to the metric value (w_i = m_i / sum m),
    and since A-Res is scale-invariant the normalisation does not change the
    selection probabilities.

    By default the module-level ``random`` functions are used, so the draw
    respects ``random.seed`` and any patching of the ``random`` module.
    """

    ALGORITHM = "A-Res"

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random
        self.algorithm = self.ALGORITHM
        self.started_at = None
        self.completed_at = None
        self.status = "NOT_STARTED"

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict mapping prize name to the list of winning employees.
        """
        self._validate(employees, prizes)
        self.started_at = datetime.now()
        self.completed_at = None
        self.status = "RUNNING"

        results = {}
        removed_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")
            candidates = [e for e in employees if e["employee_id"] not in removed_ids]
            winners = self._draw_prize(candidates, prize)
            if winners is None:
                eligible = sum(1 for e in candidates if self.weight_of(e, prize["weight_rule"]) > 0)
                print(
                    f"Not enough eligible candidates for {name}: need {quantity}, "
                    f"available {eligible}. The draw for this prize is terminated."
                )
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                removed_ids.update(w["employee_id"] for w in winners)

        self.completed_at = datetime.now()
        self.status = "COMPLETED"
        return results

    @staticmethod
    def weight_of(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _draw_prize(self, candidates, prize):
        """Return the winners in drawn order, or None if there are not enough candidates."""
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        eligible = [e for e in candidates if self.weight_of(e, rule) > 0]
        if len(eligible) < quantity:
            return None

        timer = threading.Timer(SLOW_DRAW_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(eligible, quantity, rule)
        finally:
            timer.cancel()

    def _uniform(self):
        """Return a uniform random number in (0, 1)."""
        u = self._rng.random()
        if u <= 0.0:
            u = _SMALLEST_POSITIVE
        return u

    def _a_res(self, candidates, k, rule):
        keyed = []
        for employee in candidates:
            weight = self.weight_of(employee, rule)
            u = self._uniform()
            key = math.log(u) / weight  # monotone transform of u ** (1 / weight)
            keyed.append((key, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    @staticmethod
    def _validate(employees, prizes):
        if not employees:
            raise ValueError("No employees available for the draw.")
        if not prizes or len(prizes) > MAX_PRIZES:
            raise ValueError(f"The number of prizes must be between 1 and {MAX_PRIZES}.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Invalid quantity for prize '{name}': must be a positive integer.")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate for prize '{name}' must be a boolean.")
