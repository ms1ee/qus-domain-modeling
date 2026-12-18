"""Weighted random sampling draw engine using the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Executes lottery draws without any user input."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng: random.Random | None = None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """
        Draw winners for each prize in order.

        employees: dicts with keys "name", "employee_id", "score", "tenure".
        prizes: dicts with keys "name", "quantity", "weight_rule" ("equal"|"score"|"tenure"),
                "allow_duplicate" (bool).

        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_prizes(prizes)

        pool = list(employees)
        results: dict[str, list[dict]] = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            rule = prize["weight_rule"]
            quantity = prize["quantity"]

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [emp for emp in pool if self._weight(emp, rule) > 0]
            if len(candidates) < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"only {len(candidates)} available. The draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._run_with_wait_notice(self._a_res, candidates, quantity, rule)
            results[name] = winners

            if not prize["allow_duplicate"]:
                won_ids = {id(emp) for emp in winners}
                pool = [emp for emp in pool if id(emp) not in won_ids]

            print(f"Completed {name}: {len(winners)} winner(s) drawn.")

        return results

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _weight(employee: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _a_res(self, candidates: list[dict], quantity: int, rule: str) -> list[dict]:
        """
        Algorithm A-Res (Efraimidis & Spirakis): for each item with weight w and
        uniform u in (0, 1], compute key = u ** (1 / w); select the k largest keys.
        The logarithm log(u) / w is used for numerical stability (same ordering).
        """
        keyed = []
        for emp in candidates:
            weight = self._weight(emp, rule)
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [emp for _, emp in top]

    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    def _validate_prizes(self, prizes: list[dict]):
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
                raise ValueError(f"Prize '{name}' must have a positive integer quantity.")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            if "allow_duplicate" not in prize:
                raise ValueError(f"Prize '{name}' is missing 'allow_duplicate'.")
