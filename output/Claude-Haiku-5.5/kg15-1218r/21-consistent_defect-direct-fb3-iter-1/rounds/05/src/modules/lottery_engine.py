"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading
import time

WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_ALIASES = {
    "equal": "equal",
    "uniform": "equal",
    "score": "score",
    "points": "score",
    "tenure": "tenure",
    "seniority": "tenure",
}
MIN_WEIGHT = 1e-12
WAIT_THRESHOLD_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
_MIN_POSITIVE_UNIFORM = 5e-324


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
        pass

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        normalized_prizes = [self._normalize_prize(p) for p in prizes]

        results = {}
        winner_ids = set()
        total = len(normalized_prizes)

        for index, prize in enumerate(normalized_prizes, 1):
            name = prize["name"]
            quantity = prize["quantity"]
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
        """Perform one draw, reporting long draws (> WAIT_THRESHOLD_SECONDS)."""
        notified = threading.Event()
        notify_lock = threading.Lock()

        def notify():
            with notify_lock:
                if not notified.is_set():
                    notified.set()
                    print(WAIT_MESSAGE)

        threshold = WAIT_THRESHOLD_SECONDS
        timer = threading.Timer(threshold, notify)
        timer.daemon = True

        start = time.time()
        timer.start()
        try:
            weights = self.compute_weights(candidates, weight_rule)
            selected = self.a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

        # Deterministic fallback: report the wait if the draw took too long.
        if time.time() - start > threshold:
            notify()
        return selected

    @staticmethod
    def compute_weights(candidates, weight_rule):
        """Return normalized weights: individual metric / total metric.

        equal:  metric = 1 for everyone.
        score:  metric = 1 / points (inversely proportional to points;
                non-positive points fall back to a metric of 1).
        tenure: metric = length of employment in months.
        """
        rule = WEIGHT_RULE_ALIASES.get(weight_rule)
        if rule is None:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        n = len(candidates)
        if n == 0:
            return []

        if rule == "equal":
            raw = [1.0] * n
        elif rule == "score":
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
            u = random.random()
            if u <= 0.0:
                u = _MIN_POSITIVE_UNIFORM
            # log(u ** (1/w)) = log(u) / w. The log form keeps the ordering
            # exact even when u ** (1/w) would underflow to 0.
            key = math.log(u) / weight
            keyed.append((key, index))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:quantity]]

    def _normalize_prize(self, prize):
        """Validate a prize dict leniently and return a normalized copy."""
        name = str(prize.get("name", ""))
        rule_raw = str(prize.get("weight_rule", "equal")).strip().lower()
        rule = WEIGHT_RULE_ALIASES.get(rule_raw)
        if rule is None:
            raise ValueError(f"Invalid weight rule for prize {name}")

        try:
            quantity = int(prize.get("quantity", 0))
        except (TypeError, ValueError):
            raise ValueError(f"Quantity must be a positive integer for prize {name}")
        if quantity <= 0:
            raise ValueError(f"Quantity must be a positive integer for prize {name}")

        allow_duplicate = prize.get("allow_duplicate", False)
        if isinstance(allow_duplicate, str):
            allow_duplicate = allow_duplicate.strip().lower() in ("true", "y", "yes", "1")
        else:
            allow_duplicate = bool(allow_duplicate)

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }
