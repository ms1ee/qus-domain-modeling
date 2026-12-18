"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Rules:
    - Prizes are drawn in the order given.
    - Winners always remain in the candidate pool for subsequent prizes.
    - allow_duplicate=False: a person can win at most once within the prize
      (sampling without replacement, A-Res).
    - allow_duplicate=True: the same person may be drawn more than once within
      the prize (sampling with replacement, A-Res key per slot).
    - If a prize has fewer eligible candidates than its quantity (only applies
      without duplicates), the draw for that prize is terminated (empty list
      stored) and a prompt is printed.
    """

    def __init__(self, rng=None, wait_notice_seconds=WAIT_NOTICE_SECONDS, output=print):
        # Default to the global random module so random.seed() and patches apply.
        self._rng = rng if rng is not None else random
        self._wait_notice_seconds = wait_notice_seconds
        self._output = output

    def execute_lottery(self, employees, prizes):
        """Run the draw and return {prize name: [employee dicts]} in draw order."""
        self._validate_prizes(prizes)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            allow_duplicate = prize["allow_duplicate"]
            self._output(f"Drawing {name} ({position}/{total})...")

            candidates = self._build_candidates(employees, prize)
            if not allow_duplicate and len(candidates) < quantity:
                self._output(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue
            if not candidates:
                self._output(
                    f"No eligible candidates for {name}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            selected = self._timed_draw(candidates, quantity, allow_duplicate)
            results[name] = [employees[index] for index in selected]

        return results

    def _build_candidates(self, employees, prize):
        """Return a list of (employee index, weight) pairs eligible for the prize.

        All employees remain in the pool; only employees with zero weight
        (e.g. zero months of employment under tenure weighting) are ineligible.
        """
        rule = prize["weight_rule"]
        candidates = []
        for index, employee in enumerate(employees):
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((index, weight))
        return candidates

    @staticmethod
    def _weight(employee, rule):
        """Return the unnormalized weight of an employee under a weighting rule.

        equal : every employee has weight 1.
        score : weight = 1 / max(points, 1), i.e. inversely proportional to
                participation points (non-positive points are treated as 1).
        tenure: weight = months of employment (employees with 0 months are ineligible).
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return 1.0 / max(employee["score"], 1)
        if rule == "tenure":
            return float(employee["tenure"]) if employee["tenure"] > 0 else 0.0
        raise ValueError(f"Unknown weight rule: {rule}")

    def _timed_draw(self, candidates, quantity, allow_duplicate):
        """Run the A-Res draw and show a waiting notice if it takes too long."""
        timer = threading.Timer(
            self._wait_notice_seconds, self._output, args=("Drawing, please wait...",)
        )
        timer.daemon = True
        timer.start()
        try:
            if allow_duplicate:
                return self._a_res_with_replacement(candidates, quantity)
            return self._a_res(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res(self, candidates, quantity):
        """Weighted sampling without replacement (Efraimidis-Spirakis A-Res).

        Each item gets key = u^(1/w) with u ~ Uniform(0, 1]. The items with the
        largest keys are selected. Comparing log(u)/w gives the same ordering
        and avoids numerical underflow.
        """
        keyed = []
        for index, weight in candidates:
            u = 1.0 - self._rng.random()  # (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(reverse=True)
        return [index for _, index in keyed[:quantity]]

    def _a_res_with_replacement(self, candidates, quantity):
        """Weighted sampling with replacement: each slot is an independent A-Res pick."""
        selected = []
        for _ in range(quantity):
            best_key = None
            best_index = None
            for index, weight in candidates:
                u = 1.0 - self._rng.random()  # (0, 1]
                key = math.log(u) / weight
                if best_key is None or key > best_key:
                    best_key = key
                    best_index = index
            selected.append(best_index)
        return selected

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or not isinstance(name, str):
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}: {prize.get('weight_rule')}")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be a boolean: {name}")
