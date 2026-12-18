import math
import random
import threading


class LotteryEngine:
    """Performs weighted random sampling (A-Res) for each prize in order."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    _MIN_U = 1e-300

    def __init__(self, rng=None):
        # When no generator is supplied, use the global random module so that
        # random.seed() and patched random functions are honored.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """
        Run the draw without user input.

        Prizes are drawn in order. Every employee stays in the overall pool, but
        a prize with allow_duplicate False excludes employees who already won an
        earlier prize (automatic repeat-winning exclusion). A prize with
        allow_duplicate True does not exclude previous winners.
        Returns an ordered dict: prize name -> list of winning employee dicts.
        """
        results = {}
        won_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            rule = prize.get("weight_rule", "equal")

            print(f"Drawing {name} ({index}/{total})...")

            if allow_duplicate:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in won_ids]

            weights = self.calculate_weights(candidates, rule)
            eligible = [i for i, w in enumerate(weights) if w > 0]

            if quantity <= 0 or len(eligible) < quantity:
                print(
                    f"Insufficient candidates for {name}: need {quantity}, "
                    f"available {len(eligible)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
            timer.daemon = True
            timer.start()
            try:
                chosen = self._weighted_sample_without_replacement(weights, quantity)
            finally:
                timer.cancel()

            winners = [candidates[i] for i in chosen]
            for winner in winners:
                won_ids.add(winner["employee_id"])
            results[name] = winners
            print(f"{name} drawn: {len(winners)} winner(s).")

        return results

    def calculate_weights(self, candidates, rule):
        """
        Compute normalized selection weights (individual metric / total metric).
        - equal: every candidate has the same metric.
        - score: metric = 1 / max(points, 1), i.e. inversely proportional to points
          (non-positive points are treated as 1 to avoid division by zero).
        - tenure: metric = months of employment.
        """
        if rule not in self.VALID_RULES:
            raise ValueError(f"Unknown weight rule: {rule}")
        n = len(candidates)
        if n == 0:
            return []

        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            metrics = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        else:
            metrics = [max(float(e["tenure"]), 0.0) for e in candidates]
            if sum(metrics) <= 0:
                print("All candidates have zero tenure; falling back to uniform weighting.")
                metrics = [1.0] * n

        total = sum(metrics)
        return [m / total for m in metrics]

    def _weighted_sample_without_replacement(self, weights, k):
        """
        A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.
        Computed in log form, log(u_i) / w_i, which preserves the ordering
        and avoids floating-point underflow.
        """
        keyed = []
        for idx, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = self._rng.random()
            if u <= 0.0:
                u = self._MIN_U
            keyed.append((math.log(u) / weight, idx))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [idx for _, idx in keyed[:k]]

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")
