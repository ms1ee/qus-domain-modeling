"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    def __init__(self):
        self._rng = random.Random()
        self.wait_notice_seconds = WAIT_NOTICE_SECONDS

    # ----- weights ------------------------------------------------------
    def compute_weights(self, candidates, rule):
        """Return normalized selection weights for the candidates.

        equal:  metric_i = 1
        score:  metric_i = 1 / points_i   (probability inversely proportional to points)
        tenure: metric_i = tenure_i       (probability proportional to tenure)
        individual weight = metric_i / sum(metric).
        Points below 1 are clamped to 1 to avoid division by zero.
        """
        n = len(candidates)
        if n == 0:
            return []
        if rule == "equal":
            raw = [1.0] * n
        elif rule == "score":
            raw = [1.0 / max(c["score"], 1) for c in candidates]
        elif rule == "tenure":
            raw = [float(max(c["tenure"], 0)) for c in candidates]
        else:
            raise ValueError(f"unknown weight rule: {rule}")
        total = sum(raw)
        if total <= 0:
            return [0.0] * n
        return [r / total for r in raw]

    # ----- sampling -----------------------------------------------------
    def _a_res_select(self, indices, weights, k):
        """A-Res weighted sampling without replacement.

        Each item with weight w > 0 gets key = u^(1/w) with u ~ U(0,1].
        The k largest keys win. Comparison uses log(key) = log(u)/w, which is
        order-equivalent and avoids underflow. Zero-weight items are never selected.
        """
        keyed = []
        for idx, w in zip(indices, weights):
            if w <= 0:
                continue
            u = 1.0 - self._rng.random()  # in (0, 1]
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

            timer = self._start_wait_notice()
            try:
                weights = self.compute_weights([employees[i] for i in candidates], rule)
                eligible_count = sum(1 for w in weights if w > 0)
                if eligible_count < quantity:
                    print(
                        f"Warning: not enough candidates for {name} "
                        f"(required {quantity}, available {eligible_count}). "
                        f"Draw for this prize is terminated."
                    )
                    results[name] = []
                    continue
                selected = self._a_res_select(candidates, weights, quantity)
            finally:
                timer.cancel()

            winner_indices.update(selected)
            results[name] = [employees[i] for i in selected]
            print(f"{name} draw completed: {len(selected)} winner(s).", flush=True)

        return results
