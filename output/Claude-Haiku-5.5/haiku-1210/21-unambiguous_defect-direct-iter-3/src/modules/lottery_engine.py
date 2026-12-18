import heapq
import math
import random
import threading


class LotteryEngine:
    """Performs multi-prize weighted random draws using the A-Res algorithm."""

    VALID_RULES = ("equal", "score", "tenure")
    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Runs the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict mapping prize name to the list of winning employees.
        """
        results = {}
        won_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize.get("weight_rule", "equal")
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            if rule not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._run_with_wait_notice(
                self._draw_prize, employees, won_ids, quantity, rule, allow_duplicate, name
            )
            results[name] = winners
        return results

    def _run_with_wait_notice(self, func, *args):
        """Runs func, printing a wait notice if it takes longer than the threshold."""
        done = threading.Event()

        def watcher():
            if not done.wait(self.WAIT_NOTICE_SECONDS):
                print("Drawing, please wait...", flush=True)

        thread = threading.Thread(target=watcher, daemon=True)
        thread.start()
        try:
            return func(*args)
        finally:
            done.set()
            thread.join()

    def _draw_prize(self, employees, won_ids, quantity, rule, allow_duplicate, name):
        if allow_duplicate:
            candidates = list(employees)
        else:
            candidates = [e for e in employees if e["employee_id"] not in won_ids]

        weights = self._compute_weights(candidates, rule)
        eligible = [(e, w) for e, w in zip(candidates, weights) if w > 0]
        if len(eligible) < quantity:
            print(
                f"Not enough candidates for {name}: {quantity} needed, "
                f"{len(eligible)} eligible. Draw terminated for this prize."
            )
            return []

        winners = self._weighted_sample_without_replacement(eligible, quantity)
        for winner in winners:
            won_ids.add(winner["employee_id"])
        return winners

    def _compute_weights(self, candidates, rule):
        n = len(candidates)
        if n == 0 or rule == "equal":
            return [1.0] * n
        if rule == "score":
            metrics = [float(e["score"]) for e in candidates]
        else:
            metrics = [float(e["tenure"]) for e in candidates]
        total = sum(metrics)
        if total <= 0:
            return [1.0] * n
        return [m / total for m in metrics]

    def _weighted_sample_without_replacement(self, eligible, k):
        """A-Res: key = u^(1/w); the k largest keys are selected.

        Computed in log space as log(u)/w to avoid numerical underflow.
        """
        keys = []
        for _, weight in eligible:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keys.append(math.log(u) / weight)
        top = heapq.nlargest(k, range(len(eligible)), key=keys.__getitem__)
        return [eligible[i][0] for i in top]
