"""Weighted lottery draw engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading
from operator import itemgetter


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Weighted sampling uses Algorithm A-Res (Efraimidis & Spirakis):
    each candidate i with normalized weight w_i receives key
    u_i ** (1 / w_i), where u_i is uniform in (0, 1]; the k candidates with the
    largest keys are selected. Keys are computed in log space as
    log(u_i) / w_i for numerical stability (monotonically equivalent).
    """

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule",
                "allow_duplicate".

        Prizes are drawn in the given order. Winners of a prize whose
        allow_duplicate is False are removed from the candidate pool for all
        subsequent prizes. Within a single prize, a person never wins twice.
        If a prize has fewer eligible candidates than its quantity, its draw is
        terminated (an empty list is recorded) and the next prize is drawn.

        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_employees(employees)
        self._validate_prizes(prizes)

        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            weighted = self._build_weights(candidates, prize["weight_rule"])

            if len(weighted) < quantity:
                print(f"Not enough eligible candidates for {name}: need {quantity}, "
                      f"only {len(weighted)} available. The draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                lambda: self._a_res_sample(weighted, quantity)
            )
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    # ------------------------------------------------------------ weighting
    def _build_weights(self, candidates, rule):
        """Return list of (employee, normalized_weight) with weight > 0."""
        raw = []
        for emp in candidates:
            if rule == "equal":
                value = 1.0
            elif rule == "score":
                value = float(emp["score"])
            else:
                value = float(emp["tenure"])
            if value > 0:
                raw.append((emp, value))
        total = sum(value for _, value in raw)
        if total <= 0:
            return []
        # Individual weight = individual metric value / total metric value.
        return [(emp, value / total) for emp, value in raw]

    # ------------------------------------------------------------- sampling
    def _a_res_sample(self, weighted, k):
        """Select k items without replacement using Algorithm A-Res."""
        keyed = []
        for emp, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight    # log of u ** (1 / weight)
            keyed.append((key, emp))
        top = heapq.nlargest(k, keyed, key=itemgetter(0))
        return [emp for _, emp in top]

    def _run_with_wait_notice(self, func):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    # ----------------------------------------------------------- validation
    @staticmethod
    def _validate_employees(employees):
        if not isinstance(employees, list):
            raise ValueError("employees must be a list")
        required = ("name", "employee_id", "score", "tenure")
        for emp in employees:
            if not isinstance(emp, dict):
                raise ValueError("each employee must be a dict")
            for key in required:
                if key not in emp:
                    raise ValueError(f"employee missing key: {key}")

    def _validate_prizes(self, prizes):
        if not isinstance(prizes, list) or not prizes:
            raise ValueError("prizes must be a non-empty list")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError("prize names must be unique and non-empty")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"quantity of prize '{name}' must be a positive integer")
            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"invalid weight_rule for prize '{name}'")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a bool")
