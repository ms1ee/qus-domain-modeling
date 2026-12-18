import heapq
import math
import random
import threading


class LotteryEngine:
    WEIGHT_RULES = ("equal", "score", "tenure")
    SLOW_DRAW_THRESHOLD = 3.0

    def __init__(self, rng=None):
        self._rng = rng or random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order without user input.

        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        results = {}
        total = len(prizes)
        won_any = set()          # employee IDs that won any prize so far
        won_nonrepeat = set()    # employee IDs that won a non-repeatable prize

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            excluded = set(won_nonrepeat)
            if not prize["allow_duplicate"]:
                excluded |= won_any

            candidates = [
                (emp, self._weight(emp, prize["weight_rule"]))
                for emp in employees
                if emp["employee_id"] not in excluded
            ]
            candidates = [(emp, w) for emp, w in candidates if w > 0]

            if len(candidates) < quantity:
                print(
                    f"Prize '{name}': not enough eligible candidates "
                    f"({len(candidates)} available, {quantity} required). "
                    f"Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = self._timed_draw(candidates, quantity)
            results[name] = winners

            for emp in winners:
                won_any.add(emp["employee_id"])
                if not prize["allow_duplicate"]:
                    won_nonrepeat.add(emp["employee_id"])

        return results

    # ------------------------------------------------------------ internals
    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name must not be empty.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _timed_draw(self, weighted_candidates, quantity):
        timer = threading.Timer(
            self.SLOW_DRAW_THRESHOLD,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(weighted_candidates, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, weighted_candidates, k):
        """Weighted sampling without replacement using the A-Res algorithm.

        Each item receives key = u^(1/w) with u ~ U(0,1]; the k largest keys are
        selected. The logarithmic form log(u)/w is used for numerical stability
        (it preserves the same ordering). Individual weight = metric / total metric
        is implicitly applied because normalization does not change the ordering.
        """
        keyed = []
        for employee, weight in weighted_candidates:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]
