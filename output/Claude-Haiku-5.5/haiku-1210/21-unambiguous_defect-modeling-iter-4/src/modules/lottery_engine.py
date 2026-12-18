"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs prize draws without any user input.

    A-Res (Efraimidis & Spirakis): for each eligible item with weight w,
    draw u ~ Uniform(0, 1] and compute key = u^(1/w). The k items with the
    largest keys form a weighted sample without replacement. The computation
    is performed in log space (ln key = ln(u) / w) to avoid underflow.
    Using unnormalized weights gives the same selection probabilities as the
    normalized weight formula w_i / sum(w).
    """

    ALGORITHM_NAME = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.algorithm = self.ALGORITHM_NAME
        self.started_at: datetime | None = None
        self.status = "idle"
        self.warnings: list[str] = []
        self._rng = random.Random()

    # ------------------------------------------------------------ public API
    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Run the draw in prize order.

        employees: dicts with keys name, employee_id, score, tenure.
        prizes: dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name -> list of winner dicts.
        A prize with insufficient candidates is terminated and maps to [].
        """
        self._validate(employees, prizes)
        self.started_at = datetime.now()
        self.status = "running"
        self.warnings = []

        results: dict[str, list[dict]] = {}
        won_ids: set[str] = set()
        total = len(prizes)

        try:
            for index, prize in enumerate(prizes, start=1):
                name = prize["name"]
                quantity = prize["quantity"]
                weight_rule = prize["weight_rule"]
                allow_duplicate = prize["allow_duplicate"]

                print(f"Drawing {name} ({index}/{total})...")

                pool = [
                    employee for employee in employees
                    if allow_duplicate or employee["employee_id"] not in won_ids
                ]
                eligible = []
                for employee in pool:
                    weight = self._weight(employee, weight_rule)
                    if weight > 0:
                        eligible.append((employee, weight))

                if len(eligible) < quantity:
                    message = (
                        f"Not enough candidates for {name}: need {quantity}, "
                        f"available {len(eligible)}. Draw for this prize terminated."
                    )
                    print(message)
                    self.warnings.append(message)
                    results[name] = []
                    continue

                winners = self._run_with_notice(eligible, quantity)
                results[name] = winners
                won_ids.update(winner["employee_id"] for winner in winners)
                print(f"{name} drawn: {len(winners)} winner(s).")
        except Exception:
            self.status = "failed"
            raise

        self.status = "completed"
        return results

    # ------------------------------------------------------------ internals
    def _run_with_notice(self, eligible: list[tuple[dict, float]], quantity: int) -> list[dict]:
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(eligible, quantity)
        finally:
            timer.cancel()

    def _a_res(self, eligible: list[tuple[dict, float]], quantity: int) -> list[dict]:
        keyed = []
        for index, (_, weight) in enumerate(eligible):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            keyed.append((math.log(u) / weight, index))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [eligible[index][0] for _, index in top]

    @staticmethod
    def _weight(employee: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return max(0.0, float(employee["score"]))
        if weight_rule == "tenure":
            return max(0.0, float(employee["tenure"]))
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _validate(self, employees: list[dict], prizes: list[dict]) -> None:
        if not employees:
            raise ValueError("Employee list is empty.")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > 5:
            raise ValueError("At most 5 prizes are supported.")

        required_employee_keys = ("name", "employee_id", "score", "tenure")
        for employee in employees:
            for key in required_employee_keys:
                if key not in employee:
                    raise ValueError(f"Employee record missing key: {key}")

        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {prize['name']}")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate must be a boolean: {prize['name']}")
