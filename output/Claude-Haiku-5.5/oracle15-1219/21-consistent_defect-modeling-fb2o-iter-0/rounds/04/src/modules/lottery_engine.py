"""Lottery execution using weighted random sampling (A-Res algorithm)."""
import math
import random
import threading


class LotteryEngine:
    """Runs the draw without user input.

    Employee dicts: "name", "employee_id", "score", "tenure".
    Prize dicts: "name", "quantity", "weight_rule" ("equal" | "score" | "tenure"),
    "allow_duplicate" (bool).

    Eligibility: a prize with allow_duplicate=False automatically excludes
    employees who already won an earlier prize. A prize with allow_duplicate=True
    keeps every employee eligible. Within a single prize each employee can be
    selected at most once (sampling without replacement).
    Winners are never removed from the pool for the purpose of the draw itself;
    if too few candidates remain for a prize, that prize's draw is terminated.
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    # Points are floored at 1 when computing the inverse metric 1 / points,
    # so that zero-point employees still get a finite, maximal metric value.
    MIN_POINTS_FOR_INVERSE = 1

    def __init__(self, rng=None):
        # Default to the global random module so that random.seed() and
        # patched random functions govern the draw.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        results = {}
        ever_won = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({position}/{total})...")

            if prize.get("allow_duplicate", False):
                candidates = list(employees)
            else:
                # Automatic exclusion of employees who already won a prize.
                candidates = [e for e in employees if e["employee_id"] not in ever_won]

            if len(candidates) < quantity:
                print(
                    f"Insufficient candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw for this prize terminated."
                )
                results[name] = []
                continue

            timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, print, args=(self.WAIT_MESSAGE,))
            timer.daemon = True
            timer.start()
            try:
                winners = self._weighted_sample(candidates, quantity, prize["weight_rule"])
            finally:
                timer.cancel()

            results[name] = winners
            ever_won.update(w["employee_id"] for w in winners)
            print(f"Finished drawing {name}.")
        return results

    def _draw_uniform(self):
        """Return a uniform random value in (0, 1]."""
        u = self._rng.random()
        while u == 0.0:
            u = self._rng.random()
        return u

    def _weighted_sample(self, candidates, quantity, weight_rule):
        """A-Res: key = u ** (1 / w), keep the `quantity` largest keys.

        Computed in log space: log(key) = log(u) / w, which preserves ordering
        and avoids floating-point underflow.
        """
        weights = self._compute_weights(candidates, weight_rule)
        keyed = []
        for employee, weight in zip(candidates, weights):
            u = self._draw_uniform()
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = float("-inf")
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _compute_weights(self, candidates, weight_rule):
        """Individual weight = individual metric value / total metric value."""
        n = len(candidates)
        if weight_rule == "equal":
            raw = [1.0] * n
        elif weight_rule == "score":
            # Probability inversely proportional to participation points.
            raw = [1.0 / max(e["score"], self.MIN_POINTS_FOR_INVERSE) for e in candidates]
        elif weight_rule == "tenure":
            # Probability proportional to length of employment.
            raw = [float(max(e["tenure"], 0)) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        total = sum(raw)
        if total <= 0:
            return [1.0 / n] * n
        return [r / total for r in raw]
