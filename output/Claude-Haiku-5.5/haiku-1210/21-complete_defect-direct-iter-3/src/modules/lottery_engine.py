"""Weighted random sampling lottery engine using the A-Res algorithm."""

import copy
import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes lottery draws without user input."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes) -> dict:
        """
        Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns: dict mapping prize name -> list of winning employee dicts (in draw order).
        """
        self._validate_prizes(prizes)

        results: dict[str, list[dict]] = {}
        blocked: set[str] = set()        # winners of no-repeat prizes, removed for later prizes
        winners_so_far: set[str] = set()  # everyone who has already won a prize
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            allow_dup = prize["allow_duplicate"]
            print(f"Drawing {name} ({position}/{total})...")

            excluded = set(blocked)
            if not allow_dup:
                excluded |= winners_so_far

            eligible = []
            for emp in employees:
                if str(emp["employee_id"]) in excluded:
                    continue
                weight = self._weight(emp, prize["weight_rule"])
                if weight > 0:
                    eligible.append((emp, weight))

            if len(eligible) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(eligible)}. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._draw_with_notice(eligible, quantity)
            results[name] = winners

            for winner in winners:
                eid = str(winner["employee_id"])
                winners_so_far.add(eid)
                if not allow_dup:
                    blocked.add(eid)

            names = ", ".join(w["name"] for w in winners)
            print(f"{name} winner(s): {names}")

        return results

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    @staticmethod
    def _weight(emp: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(emp["score"])
        if weight_rule == "tenure":
            return float(emp["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _draw_with_notice(self, eligible, k):
        timer = threading.Timer(
            WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(eligible, k)
        finally:
            timer.cancel()

    def _a_res(self, eligible, k):
        """
        Algorithm A-Res: for each item with weight w draw u ~ U(0,1] and
        compute key = u^(1/w); keep the k items with the largest keys.
        Computed in log space as log(u) / w for numerical stability.
        """
        keyed = []
        for emp, weight in eligible:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [copy.deepcopy(emp) for _, emp in keyed[:k]]

    @staticmethod
    def _validate_prizes(prizes) -> None:
        if not isinstance(prizes, (list, tuple)) or not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            qty = prize.get("quantity")
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                raise ValueError(f"Quantity for {name} must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for {name}.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate for {name} must be a boolean.")
