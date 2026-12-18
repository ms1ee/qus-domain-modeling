"""Lottery execution engine based on weighted random sampling (A-Res)."""

import builtins
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MIN_SCORE_METRIC = 0.5  # clamp for points <= 0 so the score weight stays finite


def _default_output(message):
    # Resolve print at call time so replacements of builtins.print take effect.
    builtins.print(message)


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Rules:
    - Prizes are drawn in the order given.
    - Winners stay in the candidate pool for subsequent prizes, but a previous
      winner is only eligible again for a prize whose allow_duplicate is True.
    - Within one prize, a person is never selected twice (A-Res without
      replacement).
    - If a prize has fewer eligible candidates than its quantity, the draw for
      that prize is terminated (empty list stored) and a prompt is printed.
    """

    def __init__(self, rng=None, wait_notice_seconds=WAIT_NOTICE_SECONDS, output=None):
        # Default to the global random module so random.seed() and patches apply.
        self._rng = rng if rng is not None else random
        self._wait_notice_seconds = wait_notice_seconds
        self._output = output if output is not None else _default_output

    def execute_lottery(self, employees, prizes):
        """Run the draw and return {prize name: [employee dicts]} in draw order."""
        self._validate_prizes(prizes)
        results = {}
        previous_winner_indices = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            self._output(f"Drawing {name} ({position}/{total})...")

            candidates = self._build_candidates(employees, prize, previous_winner_indices)
            if len(candidates) < quantity:
                self._output(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            selected = self._timed_draw(candidates, quantity)
            results[name] = [employees[index] for index in selected]
            previous_winner_indices.update(selected)

        return results

    def _build_candidates(self, employees, prize, previous_winner_indices):
        """Return a list of (employee index, weight) pairs eligible for the prize."""
        rule = prize["weight_rule"]
        allow_duplicate = prize["allow_duplicate"]
        candidates = []
        for index, employee in enumerate(employees):
            if not allow_duplicate and index in previous_winner_indices:
                continue
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((index, weight))
        return candidates

    @staticmethod
    def _weight(employee, rule):
        """Return the unnormalized weight of an employee under a weighting rule.

        equal : every employee has weight 1.
        score : weight = 1 / points (inversely proportional to participation
                points); points <= 0 are clamped to 0.5 so the weight is finite.
        tenure: weight = months of employment (0 months gives weight 0, ineligible).
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return 1.0 / max(float(employee["score"]), MIN_SCORE_METRIC)
        if rule == "tenure":
            return float(employee["tenure"]) if employee["tenure"] > 0 else 0.0
        raise ValueError(f"Unknown weight rule: {rule}")

    def _timed_draw(self, candidates, quantity):
        """Run the A-Res draw and show a waiting notice if it takes too long."""
        timer = threading.Timer(
            self._wait_notice_seconds, self._output, args=("Drawing, please wait...",)
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res(self, candidates, quantity):
        """Weighted random sampling without replacement (A-Res).

        For each candidate with weight w, draw u ~ Uniform(0, 1) and compute the
        key k = u^(1/w). The `quantity` candidates with the largest keys are
        selected.
        """
        keyed = []
        for index, weight in candidates:
            u = self._rng.random()
            key = u ** (1.0 / weight)
            keyed.append((key, index))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [index for _, index in keyed[:quantity]]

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
