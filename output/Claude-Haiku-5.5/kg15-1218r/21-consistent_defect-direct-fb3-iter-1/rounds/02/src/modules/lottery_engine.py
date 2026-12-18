"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
MIN_WEIGHT = 1e-12
WAIT_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Algorithm A-Res (Efraimidis & Spirakis): each candidate i with normalized
    weight w_i receives key u_i ** (1 / w_i), where u_i is uniform in (0, 1).
    The k candidates with the largest keys are selected.

    Rules:
    - Winners always remain in the candidate pool for subsequent prizes that
      allow repeated wins (allow_duplicate=True).
    - Prizes with allow_duplicate=False automatically exclude everyone who has
      already won an earlier prize (repeated-win exclusion).
    - Within one prize, a person can be selected at most once.
    - If there are not enough eligible candidates for a prize, the draw for
      that prize is terminated, a prompt is printed, and that prize receives
      an empty list.
    """

    def __init__(self):
        self._random = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        for prize in prizes:
            self._validate_prize(prize)

        results = {}
        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in winner_ids]

            if len(candidates) < quantity:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(need {quantity}, available {len(candidates)}). Draw terminated."
                )
                results[name] = []
                continue

            selected = self._draw(candidates, quantity, prize["weight_rule"])
            results[name] = selected
            winner_ids.update(e["employee_id"] for e in selected)

        return results

    def _draw(self, candidates, quantity, weight_rule):
        timer = threading.Timer(
            WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            weights = self.compute_weights(candidates, weight_rule)
            return self.a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def compute_weights(candidates, weight_rule):
        """Return normalized weights: individual metric / total metric.

        equal:  metric = 1 for everyone.
        score:  metric = 1 / points (inversely proportional to points;
                non-positive points fall back to a metric of 1).
        tenure: metric = length of employment in months.
        """
        if weight_rule not in WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        n = len(candidates)
        if n == 0:
            return []

        if weight_rule == "equal":
            raw = [1.0] * n
        elif weight_rule == "score":
            raw = [
                (1.0 / float(e["score"])) if float(e["score"]) > 0 else 1.0
                for e in candidates
            ]
        else:
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]

        total = sum(raw)
        if total <= 0:
            # Degenerate case (e.g. all tenures are zero): fall back to uniform.
            return [1.0 / n] * n

        weights = [r / total for r in raw]
        # Zero-metric candidates get a tiny positive weight so the A-Res key
        # stays defined; they are effectively never selected.
        return [w if w > 0 else MIN_WEIGHT for w in weights]

    def a_res_sample(self, candidates, weights, quantity):
        """Weighted sampling without replacement using A-Res."""
        keyed = []
        for index, weight in enumerate(weights):
            u = self._random.random()
            if u <= 0.0:
                u = sys_min_positive()
            # log(u ** (1/w)) = log(u) / w. Using the log form keeps the
            # ordering exact even when u ** (1/w) would underflow to 0.
            key = math.log(u) / weight
            keyed.append((key, index))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:quantity]]

    @staticmethod
    def _validate_prize(prize):
        if prize.get("weight_rule") not in WEIGHT_RULES:
            raise ValueError(f"Invalid weight rule for prize {prize.get('name')}")
        quantity = prize.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError(f"Quantity must be a positive integer for prize {prize.get('name')}")
        if not isinstance(prize.get("allow_duplicate"), bool):
            raise ValueError(f"allow_duplicate must be a boolean for prize {prize.get('name')}")


def sys_min_positive():
    """Smallest positive float used to replace a zero uniform draw."""
    return 5e-324
