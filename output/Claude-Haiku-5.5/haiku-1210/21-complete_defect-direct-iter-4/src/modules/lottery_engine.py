"""Weighted lottery engine based on the A-Res (weighted random sampling) algorithm."""
import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    def __init__(self, seed=None):
        self._random = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).
        A prize with allow_duplicate False removes its winners from the candidate
        pool for all subsequent prizes.

        Returns dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            weighted = self._build_weighted_pool(candidates, prize["weight_rule"])

            if len(weighted) < quantity:
                print(
                    f"Not enough candidates for {name}: needed {quantity}, "
                    f"available {len(weighted)}. Draw for this prize has been terminated."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(self._a_res_sample, weighted, quantity)
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    @staticmethod
    def _validate_prizes(prizes):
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
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule for prize '{name}': {prize.get('weight_rule')}")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")

    @staticmethod
    def _metric(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _build_weighted_pool(self, candidates, rule):
        """Return list of (employee, normalized_weight) with positive weight.

        Individual weight = individual metric / total metric (uniform: 1/N).
        """
        metrics = [(e, self._metric(e, rule)) for e in candidates]
        metrics = [(e, m) for e, m in metrics if m > 0]
        total = sum(m for _, m in metrics)
        if total <= 0:
            return []
        return [(e, m / total) for e, m in metrics]

    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(
            WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait...", flush=True),
        )
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    def _a_res_sample(self, weighted, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k items with the largest keys.

        Computed in log space for numerical stability: log(key_i) = log(u_i) / w_i.
        """
        keyed = []
        for index, (employee, weight) in enumerate(weighted):
            u = self._random.random()
            while u == 0.0:
                u = self._random.random()
            key = math.log(u) / weight
            keyed.append((key, index, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, _, employee in keyed[:k]]
