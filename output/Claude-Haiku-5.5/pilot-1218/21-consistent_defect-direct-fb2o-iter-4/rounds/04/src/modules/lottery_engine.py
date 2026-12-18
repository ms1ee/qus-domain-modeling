"""Weighted random draw engine based on the A-Res algorithm."""

import random
import threading

WAIT_NOTICE_SECONDS = 3.0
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

    def compute_weights(self, candidates_employees, rule):
        """Individual weight = individual metric value / total metric value
        (totals taken over the candidate pool). If the total is zero, uniform
        weights are used. Zero-metric candidates get a tiny positive weight so
        they remain eligible but are ranked last.
        """
        n = len(candidates_employees)
        if n == 0:
            return []
        metrics = [self._metric(e, rule) for e in candidates_employees]
        total = sum(metrics)
        if total <= 0:
            weights = [1.0 / n] * n
        else:
            weights = [m / total for m in metrics]
        return [max(w, _MIN_WEIGHT) for w in weights]

    # ----- sampling -----------------------------------------------------
    @staticmethod
    def _a_res_select(indices, weights, k):
        """Efraimidis-Spirakis A-Res: key_i = u_i ** (1 / w_i); keep the k largest."""
        keyed = []
        for idx, w in zip(indices, weights):
            u = random.random()
            key = u ** (1.0 / w) if u > 0.0 else 0.0
            keyed.append((key, idx))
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
                weights = self.compute_weights([employees[i] for i in candidates], rule)
                chosen = self._a_res_select(candidates, weights, quantity)
            finally:
                timer.cancel()

            winner_indices.update(chosen)
            results[name] = [employees[i] for i in chosen]
            print(f"{name} draw completed: {len(chosen)} winner(s).", flush=True)

        return results
