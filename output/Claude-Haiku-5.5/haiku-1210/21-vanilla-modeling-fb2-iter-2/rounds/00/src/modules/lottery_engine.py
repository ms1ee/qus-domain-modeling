"""Lottery execution using weighted random sampling (A-Res algorithm)."""
import math
import random
import threading
import uuid
from datetime import datetime

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
ALGORITHM_NAME = "A-Res (weighted random sampling without replacement)"


class LotteryEngine:
    """Runs lottery draws without user input."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self._last_draw = None

    @property
    def last_draw(self):
        """Metadata of the last draw (drawId, startTime, endTime, algorithm)."""
        return dict(self._last_draw) if self._last_draw else None

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule"
               ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns dict mapping prize name to the list of winning employee dicts.
        If a prize cannot be drawn because of insufficient candidates, its
        draw is terminated and an empty list is stored for it.
        Winners of a prize with allow_duplicate=False are removed from the
        candidate pool for all subsequent prizes.
        """
        self._validate_inputs(employees, prizes)
        start_time = datetime.now()
        draw_id = f"{start_time:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}"

        excluded = set()
        results = {}
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            candidates = []
            for index, employee in enumerate(employees):
                if index in excluded:
                    continue
                weight = self._weight_of(employee, prize["weight_rule"])
                if weight > 0:
                    candidates.append((index, weight))

            quantity = prize["quantity"]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: {quantity} required, "
                    f"{len(candidates)} available. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            selected = self._run_with_wait_notice(
                lambda c=candidates, q=quantity: self._a_res_sample(c, q)
            )
            results[name] = [employees[i] for i in selected]
            if not prize["allow_duplicate"]:
                excluded.update(selected)

        end_time = datetime.now()
        self._last_draw = {
            "drawId": draw_id,
            "startTime": start_time,
            "endTime": end_time,
            "algorithm": ALGORITHM_NAME,
        }
        print("Draw completed.")
        return results

    def _run_with_wait_notice(self, func):
        """Show a waiting message if the draw takes longer than WAIT_NOTICE_SECONDS."""
        timer = threading.Timer(WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, quantity):
        """A-Res: key = u^(1/w) with u~U(0,1]; take the k largest keys.

        Computed in log space as log(u)/w to avoid numerical underflow.
        Each candidate is a tuple (index, weight) with weight > 0.
        """
        keyed = []
        for index, weight in candidates:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    @staticmethod
    def _weight_of(employee, weight_rule):
        """Metric used for weighting; normalisation by the total is implicit in A-Res."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(max(employee["score"], 0))
        if weight_rule == "tenure":
            return float(max(employee["tenure"], 0))
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("No employees available for the lottery.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record is missing key '{key}'.")
        if not prizes:
            raise ValueError("No prizes configured.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Invalid quantity for prize {prize['name']}.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize {prize['name']}.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate must be boolean for prize {prize['name']}.")
