"""Weighted random sampling lottery engine (Algorithm A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without user input.

    Employees are dicts with keys "name", "employee_id", "score", "tenure".
    Prizes are dicts with keys "name", "quantity", "weight_rule"
    ("equal" | "score" | "tenure"), "allow_duplicate" (bool).
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    RULE_ALIASES = {
        "uniform": "equal",
        "equal": "equal",
        "points": "score",
        "score": "score",
        "tenure": "tenure",
        "seniority": "tenure",
    }
    MAX_PRIZES = 5

    def __init__(self):
        # Use the module-level random generator so that random.seed() applies to draws.
        self._rng = random
        self.terminated_prizes = []

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        Returns a dict mapping prize name to the list of winning employees.
        A prize whose draw is terminated (not enough candidates) maps to an
        empty list and its name is recorded in self.terminated_prizes.
        """
        prizes = self._normalize_prizes(prizes)
        self.terminated_prizes = []
        results = {}
        removed_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...")
            candidates = [e for e in employees if e["employee_id"] not in removed_ids]
            winners = self._draw_prize(candidates, prize)
            if winners is None:
                print(f"Not enough candidates left for {prize['name']}. The draw for this prize is terminated.")
                self.terminated_prizes.append(prize["name"])
                results[prize["name"]] = []
                continue

            results[prize["name"]] = winners
            if not prize["allow_duplicate"]:
                removed_ids.update(winner["employee_id"] for winner in winners)

        return results

    def _draw_prize(self, candidates, prize):
        """Run A-Res for one prize. Returns the winners, or None if terminated."""
        quantity = prize["quantity"]
        weighted = []
        for employee in candidates:
            weight = self._weight(employee, prize["weight_rule"])
            if weight > 0:
                weighted.append((employee, weight))

        if len(weighted) < quantity:
            return None

        timer = self._start_wait_timer()
        try:
            keyed = []
            for employee, weight in weighted:
                u = 1.0 - self._rng.random()  # uniform in (0, 1]
                # A-Res key u^(1/w); log is monotonic so log(u)/w gives the same ordering.
                keyed.append((math.log(u) / weight, employee))
            keyed.sort(key=lambda item: item[0], reverse=True)
            return [dict(employee) for _, employee in keyed[:quantity]]
        finally:
            timer.cancel()

    def _weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(max(employee["score"], 0))
        if rule == "tenure":
            return float(max(employee["tenure"], 0))
        raise ValueError(f"Unknown weight rule: {rule}")

    def _start_wait_timer(self):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        return timer

    def _normalize_prizes(self, prizes):
        """Validate prizes and return normalized copies."""
        self._validate_prizes(prizes)
        normalized = []
        for prize in prizes:
            rule = self.RULE_ALIASES[str(prize.get("weight_rule", "equal")).strip().lower()]
            normalized.append({
                "name": str(prize["name"]),
                "quantity": int(prize["quantity"]),
                "weight_rule": rule,
                "allow_duplicate": bool(prize.get("allow_duplicate", False)),
            })
        return normalized

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Prize name must be unique: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool):
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            try:
                quantity_int = int(quantity)
            except (TypeError, ValueError):
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            if quantity_int <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            rule_text = str(prize.get("weight_rule", "equal")).strip().lower()
            if rule_text not in self.RULE_ALIASES:
                raise ValueError(f"Invalid weight rule for prize {name}: {prize.get('weight_rule')}")
