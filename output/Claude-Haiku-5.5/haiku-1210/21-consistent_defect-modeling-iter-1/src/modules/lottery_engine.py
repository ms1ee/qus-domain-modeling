"""Lottery execution engine using weighted random sampling (A-Res algorithm)."""

import math
import random
import sys
import threading


WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5


class LotteryEngine:
    """Runs the multi-prize draw without any user input.

    Weight rules:
        "equal"  - every candidate has the same weight.
        "score"  - weight inversely proportional to participation points
                   (metric = 1 / (points + 1), so zero points is well defined).
        "tenure" - weight proportional to length of employment (metric = months).
    Each individual weight = individual metric / total metric.

    Candidate rules:
        Winners of earlier prizes always stay in the candidate pool. A prize with
        allow_duplicate=False excludes anyone who already won an earlier prize;
        allow_duplicate=True lets them compete again. Within one prize, an
        employee can win at most once.
    """

    def __init__(self, random_source=None):
        self._random = random_source if random_source is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        self._validate_prizes(prizes)
        results = {}
        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            timer = threading.Timer(WAIT_NOTICE_SECONDS, print, args=("Drawing, please wait...",))
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_prize(employees, prize, winner_ids)
            finally:
                timer.cancel()

            if winners is None:
                print(f"Not enough candidates left for {name}; the draw for this prize is terminated.")
                results[name] = []
            else:
                results[name] = winners
                winner_ids.update(winner["employee_id"] for winner in winners)
        return results

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")

    def _draw_prize(self, employees, prize, winner_ids):
        """Draw one prize. Returns the winners list, or None if candidates are insufficient."""
        allow_duplicate = prize["allow_duplicate"]
        candidates = [
            employee for employee in employees
            if allow_duplicate or employee["employee_id"] not in winner_ids
        ]
        weights = self._normalized_weights(candidates, prize["weight_rule"])
        eligible = [
            (employee, weight)
            for employee, weight in zip(candidates, weights)
            if weight > 0
        ]

        quantity = prize["quantity"]
        if len(eligible) < quantity:
            return None

        keyed = []
        for position, (_, weight) in enumerate(eligible):
            keyed.append((self._a_res_key(weight), position))
        keyed.sort(key=lambda item: item[0], reverse=True)

        return [eligible[position][0] for _, position in keyed[:quantity]]

    def _a_res_key(self, weight):
        """A-Res key u^(1/w), computed in log space: ln(u) / w (larger is better)."""
        u = self._random.random()
        if u <= 0.0:
            u = sys.float_info.min
        return math.log(u) / weight

    @staticmethod
    def _normalized_weights(candidates, rule):
        if not candidates:
            return []
        if rule == "equal":
            metrics = [1.0] * len(candidates)
        elif rule == "score":
            metrics = [1.0 / (max(employee["score"], 0) + 1) for employee in candidates]
        else:
            metrics = [float(max(employee["tenure"], 0)) for employee in candidates]

        total = sum(metrics)
        if total <= 0:
            return [0.0] * len(candidates)
        return [metric / total for metric in metrics]
