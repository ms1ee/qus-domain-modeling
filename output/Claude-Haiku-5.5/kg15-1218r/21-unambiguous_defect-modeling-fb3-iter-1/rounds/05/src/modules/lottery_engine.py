"""Weighted lottery draw engine based on the A-Res algorithm."""
from __future__ import annotations

import math
import random
import threading
from datetime import datetime

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")
MAX_PRIZES = 5


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input.

    A-Res (Efraimidis and Spirakis): each candidate i with weight w_i receives
    key u_i ** (1 / w_i), with u_i uniform in (0, 1]. The k candidates with the
    largest keys form a weighted sample without replacement. The computation is
    done in log space (log(u) / w), which gives the same ordering and avoids
    underflow. Normalising weights (w_i / sum(w)) does not change the ordering,
    so raw metric values are used directly.

    Candidates with weight 0 (zero points or zero tenure under the respective
    rule) cannot be selected by the weighted rules.
    """

    def __init__(self) -> None:
        self._rng = random.Random()
        self.algorithm = "A-Res"
        self.started_at: datetime | None = None
        self.completed_at: datetime | None = None

    def execute_lottery(self, employees, prizes):
        """Execute the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winning employee dicts.

        Repeat-win rule: an employee who won an earlier prize is excluded from a
        later prize unless both the earlier prize and the later prize allow
        repeated wins. If a prize has too few eligible candidates, its draw is
        terminated, a prompt is printed and the prize gets an empty list.
        """
        self._validate_prizes(prizes)
        self._validate_employees(employees)
        self.started_at = datetime.now()
        results: dict[str, list] = {}
        prior_winners: list[tuple[str, bool]] = []
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            excluded = self._excluded_ids(prize["allow_duplicate"], prior_winners)
            eligible = []
            for employee in employees:
                if str(employee["employee_id"]) in excluded:
                    continue
                weight = self._weight(employee, prize["weight_rule"])
                if weight > 0:
                    eligible.append((employee, weight))

            if len(eligible) < quantity:
                print(
                    f"Not enough eligible candidates for {name}: need {quantity}, "
                    f"available {len(eligible)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            selected = self._run_with_wait_notice(
                lambda candidates=eligible, count=quantity: self._a_res_sample(candidates, count)
            )
            results[name] = selected
            for winner in selected:
                prior_winners.append(
                    (str(winner["employee_id"]), bool(prize["allow_duplicate"]))
                )

        self.completed_at = datetime.now()
        return results

    # ------------------------------------------------------------- internals
    def _a_res_sample(self, eligible, quantity: int) -> list:
        keyed = []
        for employee, weight in eligible:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight  # monotonic with u ** (1 / weight)
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    @staticmethod
    def _excluded_ids(allow_now: bool, prior_winners) -> set[str]:
        excluded = set()
        for employee_id, allow_previous in prior_winners:
            if not (allow_now and allow_previous):
                excluded.add(employee_id)
        return excluded

    def _run_with_wait_notice(self, func):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_notice() -> None:
        print("Drawing, please wait...", flush=True)

    @staticmethod
    def _validate_prizes(prizes) -> None:
        if not isinstance(prizes, (list, tuple)):
            raise ValueError("prizes must be a list of prize dictionaries.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            if not isinstance(prize, dict) or any(key not in prize for key in REQUIRED_PRIZE_KEYS):
                raise ValueError(f"Each prize must contain the keys: {REQUIRED_PRIZE_KEYS}.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}.")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")

    @staticmethod
    def _validate_employees(employees) -> None:
        if not isinstance(employees, (list, tuple)):
            raise ValueError("employees must be a list of employee dictionaries.")
        ids = set()
        for employee in employees:
            if not isinstance(employee, dict) or any(
                key not in employee for key in REQUIRED_EMPLOYEE_KEYS
            ):
                raise ValueError(f"Each employee must contain the keys: {REQUIRED_EMPLOYEE_KEYS}.")
            for key in ("score", "tenure"):
                value = employee[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"Employee '{key}' must be numeric.")
            employee_id = str(employee["employee_id"])
            if employee_id in ids:
                raise ValueError(f"Duplicate employee ID: {employee_id}.")
            ids.add(employee_id)
