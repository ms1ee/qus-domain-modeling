"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5
LONG_DRAW_THRESHOLD = 3.0
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")


class LotteryEngine:
    """Runs prize draws without user input."""

    def __init__(self, rng: random.Random | None = None, wait_threshold: float = LONG_DRAW_THRESHOLD):
        self._rng = rng if rng is not None else random.Random()
        self._wait_threshold = wait_threshold
        self.messages: list[str] = []

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw all prizes in order and return {prize name: [employee, ...]}.

        Employees: dicts with keys "name", "employee_id", "score", "tenure".
        Prizes: dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        """
        self._validate_prizes(prizes)
        self.messages = []
        results: dict[str, list[dict]] = {}
        blocked: set[int] = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            candidates = [i for i in range(len(employees)) if i not in blocked]
            winner_indices = self._draw_prize(employees, candidates, prize)
            if winner_indices is None:
                results[name] = []
                continue

            results[name] = [employees[i] for i in winner_indices]
            if not prize["allow_duplicate"]:
                blocked.update(winner_indices)

        return results

    # ----------------------------------------------------------------- helpers
    def _draw_prize(self, employees: list[dict], candidates: list[int], prize: dict):
        quantity = prize["quantity"]
        weights = self._compute_weights(employees, candidates, prize["weight_rule"])
        eligible = [(index, weight) for index, weight in zip(candidates, weights) if weight > 0]

        if len(eligible) < quantity:
            message = (
                f"Insufficient candidates for '{prize['name']}': need {quantity}, "
                f"only {len(eligible)} eligible. Draw terminated for this prize."
            )
            self.messages.append(message)
            print(message)
            return None

        timer = threading.Timer(self._wait_threshold, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(eligible, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _compute_weights(employees: list[dict], candidates: list[int], rule: str) -> list[float]:
        if not candidates:
            return []
        if rule == "equal":
            return [1.0] * len(candidates)

        metric = "score" if rule == "score" else "tenure"
        values = [float(employees[i][metric]) for i in candidates]
        total = sum(values)
        if total <= 0:
            return [0.0] * len(values)
        return [value / total for value in values]

    def _a_res_sample(self, eligible: list[tuple[int, float]], quantity: int) -> list[int]:
        """Algorithm A-Res: key_i = u_i^(1/w_i); select the k largest keys.

        Computed in log space for numerical stability: key_i = ln(u_i) / w_i.
        """
        keyed = []
        for index, weight in eligible:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [index for _, index in top]

    @staticmethod
    def _validate_prizes(prizes: list[dict]) -> None:
        if not isinstance(prizes, (list, tuple)):
            raise ValueError("奖项配置必须为列表。")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项。")

        names: set[str] = set()
        for prize in prizes:
            for key in REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"奖项配置缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称 '{prize['name']}' 重复。")
            names.add(prize["name"])

            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("奖项数量必须为正整数。")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError("权重规则无效，请选择 equal / score / tenure。")
