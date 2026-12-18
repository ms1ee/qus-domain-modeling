"""Weighted lottery engine based on the A-Res algorithm (Efraimidis & Spirakis)."""

import math
import random
import threading


WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input.

    Weighted sampling uses A-Res: each eligible employee i with weight w_i
    receives key u_i ** (1 / w_i), where u_i is uniform on (0, 1]; the
    k employees with the largest keys win. Keys are computed in log-space
    (log(u_i) / w_i) for numerical stability, which preserves the ordering.
    Normalising weights to w_i / sum(w) does not change the ranking, so the
    selection probabilities match the stated weight formula.
    """

    def __init__(self):
        self._rng = random.Random()
        self._wait_notice_seconds = WAIT_NOTICE_SECONDS

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        Returns a dict mapping prize name to the list of winning employees.
        A prize whose draw cannot be completed maps to an empty list.
        """
        self._validate_inputs(employees, prizes)

        results = {}
        won_indices = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            pool = self._build_candidate_pool(employees, prize, won_indices)
            selected = self._timed_draw(pool, employees, prize)

            if selected is None:
                print(
                    f"Not enough eligible candidates for '{name}': "
                    f"{len(pool)} available, {quantity} required. "
                    f"The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            won_indices.update(selected)
            results[name] = [employees[index] for index in selected]

        return results

    # ------------------------------------------------------------------
    # Candidate pool
    # ------------------------------------------------------------------
    @staticmethod
    def _build_candidate_pool(employees, prize, won_indices):
        """Return indices of employees eligible for this prize.

        If the prize does not allow repeated wins, anyone who already won a
        prize earlier in the draw is removed from the pool.
        """
        if prize["allow_duplicate"]:
            return list(range(len(employees)))
        return [index for index in range(len(employees)) if index not in won_indices]

    # ------------------------------------------------------------------
    # Timed draw
    # ------------------------------------------------------------------
    def _timed_draw(self, pool, employees, prize):
        """Run the A-Res selection, showing a wait notice if it takes too long."""
        timer = threading.Timer(self._wait_notice_seconds, print, args=(WAIT_MESSAGE,))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_select(pool, employees, prize)
        finally:
            timer.cancel()

    # ------------------------------------------------------------------
    # A-Res weighted sampling without replacement
    # ------------------------------------------------------------------
    def _a_res_select(self, pool, employees, prize):
        """Return the list of selected employee indices, or None if not enough candidates."""
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        keyed = []
        for index in pool:
            weight = self._weight_of(employees[index], rule)
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform on (0, 1]
            key = math.log(u) / weight    # log of u ** (1 / weight)
            keyed.append((key, index))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    @staticmethod
    def _weight_of(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        if not prizes:
            raise ValueError("No prizes configured.")
        for employee in employees:
            for key in REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"Employee record is missing key '{key}'.")
            if employee["score"] < 0 or employee["tenure"] < 0:
                raise ValueError("Participation points and tenure must be non-negative.")

        names = set()
        for prize in prizes:
            name = prize.get("name")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Invalid quantity for prize '{name}'.")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be a boolean for prize '{name}'.")
