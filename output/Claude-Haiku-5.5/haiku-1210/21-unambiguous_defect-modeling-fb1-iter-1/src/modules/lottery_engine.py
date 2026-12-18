"""Weighted random sampling lottery engine using the A-Res algorithm.

A-Res (Efraimidis & Spirakis): for each candidate with weight w, draw u ~ U(0,1)
and compute key = u^(1/w). The k candidates with the largest keys are selected.
Computed in log space as log(u) / w for numerical stability.
Candidates with zero weight are only used to fill remaining slots (uniformly)
when there are not enough positive-weight candidates.
"""

import heapq
import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_ALIASES = {
    "equal": "equal",
    "uniform": "equal",
    "score": "score",
    "points": "score",
    "tenure": "tenure",
}
MAX_PRIZES = 5
WAIT_THRESHOLD_SECONDS = 3.0
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")


def normalize_weight_rule(rule):
    """Map weight rule names (interface or PRD spelling) to 'equal', 'score' or 'tenure'."""
    if not isinstance(rule, str):
        return None
    return WEIGHT_RULE_ALIASES.get(rule.strip().lower())


class LotteryEngine:
    """Runs prize draws without any user input."""

    ALGORITHM = "A-Res (weighted random sampling without replacement)"

    def __init__(self, rng=None):
        # By default use the random module itself so that random.seed() and
        # random-number patching behave as expected.
        self._rng = rng if rng is not None else random
        self.status = "idle"
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        Returns a dict mapping prize name -> list of winner records. Each winner
        record is a copy of the employee dict (name, employee_id, score, tenure).
        Prizes whose draw is terminated (not enough candidates) map to an empty list.

        Repeat-win rule: a person who has already won is excluded from a later
        prize if either the earlier prize that person won disallowed repeats, or
        the later prize itself disallows repeats.
        """
        self._validate_inputs(employees, prizes)
        self.status = "running"
        self.started_at = datetime.now()
        pool = [dict(e) for e in employees]
        results = {}
        total = len(prizes)
        all_winner_ids = set()      # employees who have won any earlier prize
        blocked_winner_ids = set()  # winners of prizes that disallow repeat wins
        try:
            for position, prize in enumerate(prizes, start=1):
                name = prize["name"]
                rule = normalize_weight_rule(prize["weight_rule"])
                print(f"Drawing {name} ({position}/{total})...")
                excluded = set(blocked_winner_ids)
                if not prize["allow_duplicate"]:
                    excluded |= all_winner_ids
                candidates = [e for e in pool if e["employee_id"] not in excluded]
                winners = self._draw_with_wait_notice(candidates, prize["quantity"], rule, name)
                results[name] = winners
                for winner in winners:
                    all_winner_ids.add(winner["employee_id"])
                    if not prize["allow_duplicate"]:
                        blocked_winner_ids.add(winner["employee_id"])
            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        finally:
            self.completed_at = datetime.now()
        return results

    # ------------------------------------------------------------ internals
    def _draw_with_wait_notice(self, pool, quantity, rule, prize_name):
        timer = threading.Timer(WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._draw_prize(pool, quantity, rule, prize_name)
        finally:
            timer.cancel()

    def _draw_prize(self, pool, quantity, rule, prize_name):
        if len(pool) < quantity:
            print(f"Not enough candidates for {prize_name}: need {quantity}, "
                  f"only {len(pool)} available. The draw for this prize is terminated.")
            return []

        positive = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                positive.append((employee, weight))

        keyed = [(self._a_res_key(weight), index) for index, (_, weight) in enumerate(positive)]
        top = heapq.nlargest(min(quantity, len(positive)), keyed)
        chosen = [dict(positive[index][0]) for _, index in top]

        if len(chosen) < quantity:
            chosen_ids = {c["employee_id"] for c in chosen}
            remaining = [dict(e) for e in pool if e["employee_id"] not in chosen_ids]
            fill = self._rng.sample(remaining, quantity - len(chosen))
            chosen.extend(fill)
        return chosen

    def _a_res_key(self, weight):
        u = self._rng.random()
        while u <= 0.0:
            u = self._rng.random()
        return math.log(u) / weight

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("No employees available for the lottery.")
        for employee in employees:
            for key in REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"Employee record is missing key '{key}'.")
        if not prizes or len(prizes) > MAX_PRIZES:
            raise ValueError(f"The number of prizes must be between 1 and {MAX_PRIZES}.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Prize name must be unique: '{name}'.")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of '{name}' must be a positive integer.")
            if normalize_weight_rule(prize.get("weight_rule")) is None:
                raise ValueError(f"Invalid weight rule for '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of '{name}' must be a boolean.")
