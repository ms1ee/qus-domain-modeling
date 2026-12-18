"""Weighted lottery draws using the A-Res algorithm."""
import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Weighting rules:
        "equal":  every candidate has the same weight.
        "score":  metric = 1 / max(points, 1); weight = metric / total metric
                  (probability inversely proportional to participation points).
        "tenure": metric = tenure months; weight = metric / total metric
                  (probability proportional to length of employment).
    Candidates with a zero metric receive a negligible positive weight, so they
    are selected only when no other candidates remain.

    Candidate pool rules:
        - Winners of earlier prizes remain in the pool for prizes that allow
          repeat wins, so they may be drawn again.
        - Prizes that do not allow repeat wins exclude everyone who has already won.
        - Within a single prize, a person is selected at most once.
    """

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")
    MIN_WEIGHT = 1e-12

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw for every prize in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize with insufficient candidates maps to an empty list.
        """
        results = {}
        winner_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize.get("allow_duplicate", False))

            if rule not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({position}/{total})...")

            if allow_duplicate:
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in winner_ids]

            if len(pool) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(pool)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            weights = self.calculate_weights(pool, rule)
            candidates = list(zip(pool, weights))

            selected = self._timed_draw(candidates, quantity)
            results[name] = selected
            winner_ids.update(emp["employee_id"] for emp in selected)
            print(f"{name} draw completed: {len(selected)} winner(s).")

        return results

    def calculate_weights(self, pool, rule):
        """Return normalized weights for the pool according to the rule."""
        count = len(pool)
        if count == 0:
            return []
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            raw = [1.0 / max(int(e["score"]), 1) for e in pool]
        elif rule == "tenure":
            raw = [float(max(int(e["tenure"]), 0)) for e in pool]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(raw)
        if total <= 0:
            return [1.0 / count] * count
        weights = [value / total for value in raw]
        return [max(w, self.MIN_WEIGHT) for w in weights]

    def _timed_draw(self, candidates, quantity):
        """Run one draw, printing a wait notice if it takes longer than 3 seconds."""
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, quantity):
        """A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u uniform in (0, 1]; the k items with
        the largest keys are selected. The log form log(u)/w is used for
        numerical stability, which preserves the same ordering.
        """
        keyed = []
        for emp, weight in candidates:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((emp, key))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[1])
        return [dict(emp) for emp, _ in top]
