"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            selected = self._draw_with_timer(pool, prize)
            if selected is None:
                print(
                    f"Warning: not enough eligible candidates for '{name}'. "
                    "The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = selected
            if not prize["allow_duplicate"]:
                winner_ids = {id(emp) for emp in selected}
                pool = [emp for emp in pool if id(emp) not in winner_ids]

        return results

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _validate_prizes(self, prizes):
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity for '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate for '{name}' must be a boolean.")

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _draw_with_timer(self, pool, prize):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(pool, prize["quantity"], prize["weight_rule"])
        finally:
            timer.cancel()

    def _metric(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, pool, quantity, rule):
        """A-Res weighted sampling without replacement.

        Normalized weight of each candidate: w_i = metric_i / sum(metric).
        Each candidate receives key k_i = u_i ** (1 / w_i) with u_i ~ U(0, 1);
        the quantity candidates with the largest keys are selected. The
        logarithmic form log(u_i) / w_i is used for numerical stability.
        Returns None when there are not enough candidates with positive weight.
        """
        metrics = []
        for emp in pool:
            metric = self._metric(emp, rule)
            if metric > 0:
                metrics.append((emp, metric))

        if len(metrics) < quantity:
            return None

        total_metric = sum(metric for _, metric in metrics)
        keyed = []
        for emp, metric in metrics:
            weight = metric / total_metric
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, emp))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]
