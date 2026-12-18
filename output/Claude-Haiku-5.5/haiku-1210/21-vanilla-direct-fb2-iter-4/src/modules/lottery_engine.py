"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading

from modules.statistics_utils import mean  # noqa: F401  (kept for consistency of module family)


class LotteryEngine:
    """Executes prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng: random.Random = None):
        self._rng = rng or random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure"
        prize: dict with keys "name", "quantity", "weight_rule" ("equal"|"score"|"tenure"),
               "allow_duplicate" (bool)

        Candidate rules:
        - A prize with allow_duplicate=False draws only from employees who have not won any earlier prize.
        - A prize with allow_duplicate=True draws from all employees (repeated wins allowed).
        - Winners of every prize are recorded so later non-duplicate prizes exclude them.
        - If a prize has fewer eligible candidates than its quantity, that draw is terminated
          with a prompt and the prize receives an empty list.

        Returns dict mapping prize name -> list of winning employee dicts.
        """
        results = {}
        winner_indices = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({position}/{total_prizes})...")

            if prize["allow_duplicate"]:
                candidates = list(range(len(employees)))
            else:
                candidates = [i for i in range(len(employees)) if i not in winner_indices]

            weights = self._compute_weights(employees, candidates, prize["weight_rule"])
            eligible = [(index, weight) for index, weight in zip(candidates, weights) if weight > 0]

            if quantity <= 0 or len(eligible) < quantity:
                print(
                    f"Insufficient candidates for {name}: {quantity} needed, "
                    f"{len(eligible)} available. Draw terminated for this prize."
                )
                results[name] = []
                continue

            timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
            timer.daemon = True
            timer.start()
            try:
                chosen = self._a_res_select(eligible, quantity)
            finally:
                timer.cancel()

            results[name] = [employees[index] for index in chosen]
            winner_indices.update(chosen)
            print(f"{name} draw completed ({len(chosen)} winner(s)).")

        return results

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")

    def _compute_weights(self, employees, indices, weight_rule):
        """Normalized weights: individual metric value / total metric value."""
        if weight_rule == "equal":
            return [1.0] * len(indices)
        if weight_rule == "score":
            metrics = [float(employees[i]["score"]) for i in indices]
        elif weight_rule == "tenure":
            metrics = [float(employees[i]["tenure"]) for i in indices]
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        total = sum(metrics)
        if total <= 0:
            print("Total metric value is zero; falling back to uniform weighting.")
            return [1.0] * len(indices)
        return [metric / total for metric in metrics]

    def _a_res_select(self, eligible, k):
        """
        A-Res weighted sampling without replacement.

        Each item receives key u^(1/w) with u ~ U(0,1); the k largest keys are selected.
        Computed in log space as log(u)/w, which preserves the same ordering.
        """
        keyed = []
        for index, weight in eligible:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:k]]
