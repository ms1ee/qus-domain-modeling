import math
import random
import threading

LONG_DRAW_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs weighted random sampling (A-Res) for each prize in order."""

    def __init__(self):
        self._rng = random.Random()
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

            allow_duplicate = bool(prize.get("allow_duplicate", False))
            # Winners always stay in the pool. When duplicates are not allowed for this
            # prize, people already selected in earlier prizes are not eligible for it.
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
        timer = threading.Timer(LONG_DRAW_SECONDS, lambda: print(WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            weights = self._normalized_weights(candidates, rule)
            return self._a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

    def _normalized_weights(self, candidates, rule):
        count = len(candidates)
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            raw = [1.0 / max(e["score"], 1) for e in candidates]
        else:
            # Probability proportional to length of employment.
            raw = [float(max(e["tenure"], 0)) for e in candidates]

        total = sum(raw)
        if total <= 0:
            return [1.0 / count] * count
        # Individual weight = individual metric value / total metric value
        return [value / total for value in raw]

    def _a_res_sample(self, items, weights, k):
        """Efficient weighted sampling without replacement (A-Res)."""
        keyed = []
        for index, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            tiebreak = self._rng.random()
            if weight > 0:
                # Key u^(1/w) ranked via its monotonic logarithm log(u)/w
                primary = math.log(u) / weight
            else:
                primary = -math.inf
            keyed.append((primary, tiebreak, index))
        keyed.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [items[index] for _, _, index in keyed[:k]]
