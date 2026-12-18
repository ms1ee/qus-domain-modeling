"""Weighted random sampling draw engine based on the A-Res algorithm."""
import math
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")
MAX_PRIZES = 5


class LotteryEngine:
    """Executes the draw without user input.

    Weighting:
      - "equal":  weight = 1 for everyone.
      - "score":  weight = 1 / (participation points + 1), i.e. inversely proportional to points.
                  (The +1 avoids division by zero for employees with 0 points.)
      - "tenure": weight = length of employment in months (probability proportional to tenure).
                  Employees with zero tenure have zero weight and cannot be selected.

    Sampling: A-Res. Each candidate gets key = u ** (1 / w) with u uniform in (0, 1];
    the `quantity` candidates with the largest keys win. Keys are computed as
    log(u) / w, which is order-equivalent and numerically stable.

    Repeat rules:
      - A prize with allow_duplicate=True draws from the full employee list
        (earlier winners remain in the candidate pool).
      - A prize with allow_duplicate=False excludes everyone who has already won
        an earlier prize.
      - No employee can win the same prize twice.
    """

    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self, random_source=None):
        self._random = random_source if random_source is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        self._validate_employees(employees)
        self._validate_prizes(prizes)

        results = {}
        already_won = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            excluded = set() if prize["allow_duplicate"] else set(already_won)
            winners = self._draw_prize(employees, prize, excluded)
            if winners is None:
                results[name] = []
                continue
            results[name] = winners
            for winner in winners:
                already_won.add(winner["employee_id"])
        return results

    def _draw_prize(self, employees, prize, excluded):
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        name = prize["name"]

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            candidates = []
            for employee in employees:
                if employee["employee_id"] in excluded:
                    continue
                weight = self._weight(employee, rule)
                if weight > 0:
                    candidates.append((employee, weight))

            if len(candidates) < quantity:
                print(
                    f"候选人不足：奖项“{name}”需要 {quantity} 人，当前仅有 {len(candidates)} 名可用候选人，"
                    f"本奖项抽奖已终止。"
                )
                return None

            keyed = []
            for index, (employee, weight) in enumerate(candidates):
                u = 1.0 - self._random.random()  # uniform in (0, 1]
                key = math.log(u) / weight
                keyed.append((key, index, employee))
            keyed.sort(key=lambda item: (-item[0], item[1]))
            return [dict(employee) for _, _, employee in keyed[:quantity]]
        finally:
            timer.cancel()

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return 1.0 / (float(employee["score"]) + 1.0)
        return float(employee["tenure"])

    @staticmethod
    def _validate_employees(employees):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        for employee in employees:
            for key in REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"员工数据缺少字段：{key}")

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("至少需要配置一个奖项。")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"奖项数量不能超过 {MAX_PRIZES} 个。")
        names = set()
        for prize in prizes:
            for key in REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"奖项数据缺少字段：{key}")
            name = prize["name"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError("奖项名称不能为空。")
            if name in names:
                raise ValueError(f"奖项名称“{name}”重复，名称必须唯一。")
            names.add(name)
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项“{name}”的数量必须为正整数。")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"奖项“{name}”的权重规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项“{name}”的重复中奖设置必须为布尔值。")
