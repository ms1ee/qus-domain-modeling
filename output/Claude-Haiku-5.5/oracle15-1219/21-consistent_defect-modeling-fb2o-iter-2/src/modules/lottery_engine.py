import math
import random
import sys
import time

LONG_DRAW_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
# Metric used for non-positive participation points, where 1/points is undefined or
# unbounded. Such employees get the largest inverse metric, the limit of 1/points.
ZERO_POINTS_EPSILON = 1e-6


class LotteryEngine:
    """Runs weighted random sampling (A-Res) for each prize in order."""

    def __init__(self):
        self.messages = []

    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in the given order without user input.
        employees: dicts with keys name, employee_id, score, tenure.
        prizes: dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict {prize name: [winning employee dicts]}.
        """
        self.messages = []
        results = {}
        winner_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            if rule not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {rule}")

            print(f"Drawing {name} ({position}/{total})...")

            # Automatic exclusion: people who already won a prize in this draw are
            # removed from the candidate pool for later prizes unless this prize
            # explicitly allows repeated wins. Within one prize, A-Res never selects
            # the same person twice.
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            candidates = [e for e in employees
                          if allow_duplicate or e["employee_id"] not in winner_ids]

            if quantity <= 0 or len(candidates) < quantity:
                message = (f"{name}: not enough candidates (needed {quantity}, "
                           f"available {len(candidates)}). Draw for this prize terminated.")
                self.messages.append(message)
                print(message)
                results[name] = []
                continue

            selected = self._timed_draw(candidates, rule, quantity)
            for employee in selected:
                winner_ids.add(employee["employee_id"])
            results[name] = selected

        return results

    def _timed_draw(self, candidates, rule, quantity):
        start = time.monotonic()
        weights = self._normalized_weights(candidates, rule)
        selected = self._a_res_sample(candidates, weights, quantity)
        if time.monotonic() - start > LONG_DRAW_SECONDS:
            print(WAIT_MESSAGE)
        return selected

    def _metric(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            # Probability inversely proportional to participation points.
            points = employee["score"]
            if points > 0:
                return 1.0 / points
            return 1.0 / ZERO_POINTS_EPSILON
        # Probability proportional to length of employment.
        return float(max(employee["tenure"], 0))

    def _normalized_weights(self, candidates, rule):
        count = len(candidates)
        raw = [self._metric(e, rule) for e in candidates]
        total = sum(raw)
        if total <= 0:
            return [1.0 / count] * count
        # Individual weight = individual metric value / total metric value
        return [value / total for value in raw]

    def _a_res_sample(self, items, weights, k):
        """
        Weighted random sampling without replacement (Algorithm A-Res).
        Each item gets key = u^(1/w) with u uniform in (0, 1). Keys are ranked through
        their monotonic logarithm log(u)/w, which avoids floating-point underflow;
        the k largest keys win.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight > 0:
                u = random.random()
                if u <= 0.0:
                    u = sys.float_info.min
                key = math.log(u) / weight
            else:
                key = -math.inf  # zero-weight items are only chosen when nothing else remains
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [items[index] for _, index in keyed[:k]]
