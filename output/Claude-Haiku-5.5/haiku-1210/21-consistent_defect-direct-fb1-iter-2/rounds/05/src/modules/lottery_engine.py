import math
import random
import time


class LotteryEngine:
    """Runs multi-prize weighted draws using the A-Res algorithm."""

    WAIT_THRESHOLD_SECONDS = 3.0
    MIN_POINTS = 1e-6  # avoids division by zero while keeping inverse proportionality

    def __init__(self, rng=None):
        self._rng = rng or random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order and return {prize name: [winning employees]}.

        Winners remain in the candidate pool for subsequent prizes. A prize with
        allow_duplicate=False excludes employees who already won an earlier prize.
        If there are not enough eligible candidates, the draw for that prize is
        terminated (an empty list is recorded) and a prompt is printed.
        """
        results = {}
        previous_winner_ids = set()
        total = len(prizes)

        for idx, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({idx}/{total})...")

            if prize["allow_duplicate"]:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in previous_winner_ids]

            weights = [self.calculate_weight(e, prize["weight_rule"]) for e in candidates]
            eligible = sum(1 for w in weights if w > 0)
            quantity = prize["quantity"]

            if eligible < quantity:
                print(
                    f"Prompt: not enough candidates for {name} "
                    f"(needed {quantity}, available {eligible}). The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._timed_draw(candidates, weights, quantity)
            results[name] = winners
            previous_winner_ids.update(w["employee_id"] for w in winners)

        return results

    def _timed_draw(self, candidates, weights, quantity):
        start = time.monotonic()
        winners = self.weighted_sample(candidates, weights, quantity)
        elapsed = time.monotonic() - start
        if elapsed > self.WAIT_THRESHOLD_SECONDS:
            print("Drawing, please wait...")
        return winners

    def calculate_weight(self, employee, weight_rule):
        """Return the raw (unnormalized) weight for an employee.

        equal:  1
        score:  inversely proportional to participation points
        tenure: proportional to length of employment in months
        """
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return 1.0 / max(float(employee["score"]), self.MIN_POINTS)
        if weight_rule == "tenure":
            return max(float(employee["tenure"]), 0.0)
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def weighted_sample(self, items, weights, k):
        """A-Res weighted sampling without replacement.

        Each item receives key u^(1/w) with u ~ Uniform(0, 1]; the k items with the
        largest keys are selected. Computed in log space for numerical stability:
        key = ln(u) / w, which preserves the ordering of u^(1/w).
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # in (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [items[index] for _, index in keyed[:k]]
