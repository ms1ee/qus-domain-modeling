"""Lottery execution using weighted random sampling (A-Res)."""

import math
import random
import threading
from datetime import datetime


WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5


class LotteryEngine:
    """Runs the draw without user input.

    Employees: dicts with keys "name", "employee_id", "score", "tenure".
    Prizes: dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.last_draw_info = {}

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _validate(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        names = set()
        for prize in prizes:
            name = prize["name"]
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity of '{name}' must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for '{name}'.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate of '{name}' must be a boolean.")

    def _a_res_select(self, candidates, quantity, rule):
        """A-Res: key_i = u_i^(1/w_i), keep the `quantity` items with largest keys.

        Computed in log-space for numerical stability: key_i = ln(u_i) / w_i.
        Returns the list of selected employees, or None if there are not enough
        candidates with positive weight.
        """
        keyed = []
        for idx, emp in enumerate(candidates):
            weight = self._weight(emp, rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, idx, emp))
        if len(keyed) < quantity:
            return None
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in keyed[:quantity]]

    @staticmethod
    def _run_with_wait_notice(func):
        timer = threading.Timer(
            WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    # ------------------------------------------------------------- public
    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        Returns dict mapping prize name -> list of winning employee dicts.
        If a prize cannot be filled, its list is empty and a prompt is shown.
        """
        self._validate(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)
        risk = any(p["allow_duplicate"] for p in prizes[:-1])
        self.last_draw_info = {
            "algorithm": "A-Res",
            "started_at": datetime.now(),
            "status": "running",
            "repeat_winner_risk_detected": risk,
        }

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            winners = self._run_with_wait_notice(
                lambda p=prize: self._a_res_select(pool, p["quantity"], p["weight_rule"])
            )
            if winners is None:
                print(
                    f"Warning: not enough candidates left for '{name}' "
                    f"(needed {prize['quantity']}, available {len(pool)}). "
                    f"Draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = list(winners)
            if not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        self.last_draw_info["status"] = "completed"
        self.last_draw_info["finished_at"] = datetime.now()
        return results
