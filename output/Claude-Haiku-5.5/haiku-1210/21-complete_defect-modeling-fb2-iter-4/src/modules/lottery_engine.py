"""Lottery execution using the A-Res weighted random sampling algorithm."""

import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Runs the draw without any user input."""

    def __init__(self) -> None:
        self.algorithm = "A-Res (weighted random sampling)"
        self.status = "idle"
        self.started_at: datetime | None = None
        # prize name -> list of {"index", "selection_key", "employee"}
        self.details: dict[str, list[dict]] = {}

    # ------------------------------------------------------------ public API
    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """
        Draw prizes in the given order.

        employees: dicts with "name", "employee_id", "score", "tenure".
        prizes: dicts with "name", "quantity", "weight_rule", "allow_duplicate".
        Returns {prize name: [employee dicts]} in prize order.

        Repeat-win rules:
          - A prize with allow_duplicate=False never awards anyone who has already
            won any earlier prize in this draw.
          - Winners of a prize with allow_duplicate=False are removed from the
            candidate pool for all subsequent prizes.
          - A prize with allow_duplicate=True does not exclude anyone.
        """
        self._validate_inputs(employees, prizes)

        self.status = "running"
        self.started_at = datetime.now()
        self.details = {}
        results: dict[str, list[dict]] = {}

        pool = list(employees)
        already_won: set[str] = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            if prize["allow_duplicate"]:
                eligible = list(pool)
            else:
                eligible = [e for e in pool if e["employee_id"] not in already_won]

            candidates = [e for e in eligible if self._weight(e, rule) > 0]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                self.details[name] = []
                continue

            selected = self._draw_with_notice(candidates, quantity, rule)

            winners = []
            detail_list = []
            for rank, (selection_key, employee) in enumerate(selected, start=1):
                winners.append(employee)
                detail_list.append(
                    {"index": rank, "selection_key": selection_key, "employee": employee}
                )
            results[name] = winners
            self.details[name] = detail_list

            for winner in winners:
                already_won.add(winner["employee_id"])

            if not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        self.status = "completed"
        return results

    # ------------------------------------------------------------- internals
    def _validate_inputs(self, employees: list[dict], prizes: list[dict]) -> None:
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"员工数据缺少字段：{key}")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项数据缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("奖项数量必须为正整数。")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"无效的权重规则：{prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate 必须为布尔值。")

    @staticmethod
    def _weight(employee: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _draw_with_notice(self, candidates: list[dict], quantity: int, rule: str):
        """Run A-Res while showing a notice if the draw takes longer than 3 seconds."""
        timer = threading.Timer(
            WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait...", flush=True),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _a_res(self, candidates: list[dict], quantity: int, rule: str):
        """
        A-Res (Efraimidis & Spirakis): for each candidate with weight w, draw
        u ~ U(0,1) and compute the key u^(1/w). The `quantity` candidates with
        the largest keys are selected. Weights are integers >= 1 here, so the
        keys cannot underflow.
        """
        keyed = []
        for employee in candidates:
            weight = self._weight(employee, rule)
            u = random.random()
            while u <= 0.0:
                u = random.random()
            key = u ** (1.0 / weight)
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return keyed[:quantity]
