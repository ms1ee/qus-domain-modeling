"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    A-Res (Efraimidis & Spirakis): for each candidate with weight w, draw u ~ U(0,1)
    and compute key = u^(1/w). The k candidates with the largest keys are selected.
    Keys are compared in log space: log(key) = log(u) / w (same ordering, better precision).

    Candidates are shuffled before keys are computed so that ties are broken at random
    rather than by position in the employee list.

    By default the global `random` module is used, so seeding `random` makes
    draws reproducible. A dedicated random.Random instance may be passed instead.
    """

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random
        self.messages = []

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """Run the draw in prize order.

        Args:
            employees: list of dicts with keys name, employee_id, score, tenure.
            prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns:
            dict mapping prize name -> list of winning employee dicts (in prize order).
            A prize whose draw was terminated maps to an empty list.
        """
        self.messages = []
        self._validate_inputs(employees, prizes)

        pool = list(employees)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...", flush=True)
            winners = self._draw_one(pool, prize)
            results[prize["name"]] = winners
            if winners and not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]
        return results

    # ----------------------------------------------------------------- internals
    def _draw_one(self, pool: list, prize: dict) -> list:
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        candidates = []
        for emp in pool:
            weight = self._weight(emp, rule)
            if weight > 0:
                candidates.append((emp, weight))

        if len(candidates) < quantity:
            message = (
                f"Prize '{prize['name']}': not enough candidates "
                f"(needed {quantity}, available {len(candidates)}). Draw terminated."
            )
            self.messages.append(message)
            print(message, flush=True)
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._show_wait_message)
        timer.daemon = True
        timer.start()
        try:
            self._rng.shuffle(candidates)
            keyed = []
            for emp, weight in candidates:
                u = self._rng.random()
                while u <= 0.0:
                    u = self._rng.random()
                keyed.append((math.log(u) / weight, emp))
            keyed.sort(key=lambda item: item[0], reverse=True)
            winners = [emp for _, emp in keyed[:quantity]]
        finally:
            timer.cancel()
        return winners

    @staticmethod
    def _show_wait_message() -> None:
        print("Drawing, please wait...", flush=True)

    def _weight(self, employee: dict, rule: str) -> float:
        """Unnormalised weight. Normalising (w_i / sum w) does not change A-Res ordering."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            value = employee.get("score", 0)
        else:
            value = employee.get("tenure", 0)
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        if math.isnan(number) or number <= 0:
            return 0.0
        return number

    def _validate_inputs(self, employees: list, prizes: list) -> None:
        if not isinstance(employees, list):
            raise ValueError("employees must be a list")
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"employee is missing key '{key}'")
        if not isinstance(prizes, list):
            raise ValueError("prizes must be a list")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"prize is missing key '{key}'")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name '{prize['name']}'")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("prize quantity must be a positive integer")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"invalid weight rule '{prize['weight_rule']}'")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean")
