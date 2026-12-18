"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
_TINY = 1e-300
_MIN_WEIGHT = 1e-12


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    def __init__(self):
        self.wait_notice_seconds = WAIT_NOTICE_SECONDS

    # ----- weights ------------------------------------------------------
    @staticmethod
    def _metric(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            # Probability inversely proportional to participation points.
            return 1.0 / max(employee["score"], 1)
        if rule == "tenure":
            # Probability proportional to length of employment.
            return float(max(employee["tenure"], 0))
        raise ValueError(f"unknown weight rule: {rule}")

    def compute_weights(self, employees, rule, candidates=None):
        """Return individual weights: metric_i / total metric value.

        The total is taken over the full employee list. Returns a list aligned
        with `candidates` (indices into `employees`); if `candidates` is None,
        aligned with `employees`. If the total metric is zero, uniform weights
        are used. Zero-metric candidates receive a tiny positive weight so they
        remain eligible (ranked last) rather than being silently dropped.
        """
        if candidates is None:
            candidates = list(range(len(employees)))
        metrics = [self._metric(e, rule) for e in employees]
        total = sum(metrics)
        if total <= 0:
            weights = [1.0 / len(employees)] * len(employees) if employees else []
        else:
            weights = [m / total for m in metrics]
        return [max(weights[i], _MIN_WEIGHT) for i in candidates]

    # ----- sampling -----------------------------------------------------
    @staticmethod
    def _a_res_select(indices, weights, k):
        """Efraimidis-Spirakis A-Res weighted sampling without replacement.

        Each item with weight w > 0 gets key = u^(1/w), u ~ U(0,1).
        The k largest keys are selected. Comparison uses log(key) = log(u)/w,
        which preserves the ordering and avoids underflow.
        """
        keyed = []
        for idx, w in zip(indices, weights):
            u = random.random()
            if u <= 0.0:
                u = _TINY
            keyed.append((math.log(u) / w, idx))
        keyed.sort(key=lambda t: t[0], reverse=True)
        return [idx for _, idx in keyed[:k]]

    def _start_wait_notice(self):
        timer = threading.Timer(
            self.wait_notice_seconds,
            lambda: print("Drawing, please wait...", flush=True),
        )
        timer.daemon = True
        timer.start()
        return timer

    # ----- public API ---------------------------------------------------
    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name -> list of winning employee dicts.
        """
        results = {}
        winner_indices = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({position}/{total_prizes})...", flush=True)

            if allow_duplicate:
                candidates = list(range(len(employees)))
            else:
                candidates = [i for i in range(len(employees)) if i not in winner_indices]

            if len(candidates) < quantity:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(required {quantity}, available {len(candidates)}). "
                    f"Draw for this prize is terminated."
                )
                results[name] = []
                continue

            timer = self._start_wait_notice()
            try:
                weights = self.compute_weights(employees, rule, candidates)
                selected = self._a_res_select(candidates, weights, quantity)
            finally:
                timer.cancel()

            winner_indices.update(selected)
            results[name] = [employees[i] for i in selected]
            print(f"{name} draw completed: {len(selected)} winner(s).", flush=True)

        return results
