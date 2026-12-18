"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime


class NotEnoughCandidatesError(Exception):
    def __init__(self, available):
        super().__init__(f"available candidates: {available}")
        self.available = available


class LotteryEngine:
    ALGORITHM_NAME = "A-Res"
    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")
    WEIGHT_ALIASES = {
        "uniform": "equal",
        "equal": "equal",
        "points": "score",
        "point": "score",
        "score": "score",
        "tenure": "tenure",
        "months": "tenure",
    }

    def __init__(self):
        self._random = random.Random()
        self.algorithm = self.ALGORITHM_NAME
        self.started_at = None
        self.status = "idle"
        self.selection_probabilities = {}

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order and return {prize name: [employee, ...]}."""
        prizes = self._validate_prizes(prizes)
        self.started_at = datetime.now()
        self.status = "running"
        self.selection_probabilities = {}
        results = {}
        excluded_ids = set()
        total = len(prizes)
        try:
            for position, prize in enumerate(prizes, start=1):
                name = prize["name"]
                print(f"Drawing {name} ({position}/{total})...")
                waiter = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._notify_wait)
                waiter.daemon = True
                waiter.start()
                try:
                    winners = self._draw_prize(employees, prize, excluded_ids)
                except NotEnoughCandidatesError as exc:
                    print(f"Not enough eligible candidates for {name} "
                          f"(needed {prize['quantity']}, {exc.available} available). "
                          f"Draw for this prize is terminated.")
                    results[name] = []
                    continue
                finally:
                    waiter.cancel()
                results[name] = winners
                if not prize["allow_duplicate"]:
                    excluded_ids.update(emp["employee_id"] for emp in winners)
                print(f"{name} drawn: {len(winners)} winner(s).")
            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        return results

    def _draw_prize(self, employees, prize, excluded_ids):
        quantity = int(prize["quantity"])
        rule = prize["weight_rule"]
        candidates = []
        for emp in employees:
            if emp["employee_id"] in excluded_ids:
                continue
            weight = self._weight(emp, rule)
            if weight > 0:
                candidates.append((emp, weight))

        if len(candidates) < quantity:
            raise NotEnoughCandidatesError(len(candidates))

        total_weight = sum(weight for _, weight in candidates)
        keyed = []
        for emp, weight in candidates:
            u = 1.0 - self._random.random()  # in (0, 1]
            key = math.log(u) / weight       # monotone with u ** (1 / weight)
            keyed.append((key, emp, weight / total_weight))
        keyed.sort(key=lambda item: item[0], reverse=True)
        chosen = keyed[:quantity]
        self.selection_probabilities[prize["name"]] = {
            emp["employee_id"]: probability for _, emp, probability in chosen
        }
        return [emp for _, emp, _ in chosen]

    def _weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        normalized = []
        names = set()
        for prize in prizes:
            if "name" not in prize:
                raise ValueError("Prize is missing key: name")
            name = str(prize["name"])
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = int(prize.get("quantity", 1))
            if quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            raw_rule = str(prize.get("weight_rule", "equal")).strip().lower()
            rule = self.WEIGHT_ALIASES.get(raw_rule)
            if rule is None or rule not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {prize.get('weight_rule')}")
            normalized.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": bool(prize.get("allow_duplicate", False)),
            })
        return normalized

    def _notify_wait(self):
        print("Drawing, please wait...")
