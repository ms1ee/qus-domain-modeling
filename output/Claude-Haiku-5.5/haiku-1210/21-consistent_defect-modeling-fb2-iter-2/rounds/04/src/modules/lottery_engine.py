import math
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5
WAIT_MESSAGE_DELAY = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
MIN_POSITIVE_WEIGHT = 1e-12


class LotteryEngine:
    """Runs weighted random sampling (A-Res) for each prize in order."""

    def __init__(self, rng=None, wait_threshold=WAIT_MESSAGE_DELAY):
        # rng: optional object with a random() method; defaults to the random module.
        self._rng = rng
        self._wait_threshold = wait_threshold

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def execute_lottery(self, employees, prizes):
        """
        Run the draw without user input.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict: prize name -> list of winner employee dicts.

        Winners remain in the candidate pool for subsequent prizes.
        A prize with allow_duplicate=False excludes every employee who has
        already won a previous prize. Within one prize, the same employee is
        never selected twice (sampling without replacement).
        """
        self._validate(employees, prizes)

        results = {}
        won_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...")
            winners = self._draw_single_prize(employees, prize, won_ids)
            if winners is None:
                print(f"候选人不足，奖项“{prize['name']}”的抽奖已终止。")
                results[prize["name"]] = []
                continue
            results[prize["name"]] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        print("Lottery completed.")
        return results

    # ------------------------------------------------------------------ #
    # Random source
    # ------------------------------------------------------------------ #
    def _random(self):
        if self._rng is not None:
            return self._rng.random()
        return random.random()

    # ------------------------------------------------------------------ #
    # Drawing
    # ------------------------------------------------------------------ #
    def _draw_single_prize(self, employees, prize, won_ids):
        timer = threading.Timer(self._wait_threshold, lambda: print(WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            return self._select_winners(employees, prize, won_ids)
        finally:
            timer.cancel()

    def _select_winners(self, employees, prize, won_ids):
        quantity = prize["quantity"]
        allow_duplicate = prize["allow_duplicate"]
        candidates = [
            emp
            for emp in employees
            if allow_duplicate or emp["employee_id"] not in won_ids
        ]
        if len(candidates) < quantity:
            return None

        weights = self.compute_weights(candidates, prize["weight_rule"])

        # A-Res (Efraimidis & Spirakis): key = u^(1/w), keep the k largest keys.
        # Computed as log(key) = log(u) / w to avoid numerical underflow.
        # Zero-weight candidates keep a tiny positive weight so they are
        # selectable only after all positive-weight candidates.
        keyed = []
        for idx, weight in enumerate(weights):
            w = weight if weight > 0 else MIN_POSITIVE_WEIGHT
            u = self._random()
            while u <= 0.0:
                u = self._random()
            keyed.append((math.log(u) / w, idx))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(candidates[idx]) for _, idx in keyed[:quantity]]

    # ------------------------------------------------------------------ #
    # Weights
    # ------------------------------------------------------------------ #
    @staticmethod
    def compute_weights(candidates, rule):
        """
        Normalized weights for the candidates.
        equal:  every employee has the same weight.
        score:  inversely proportional to participation points, i.e.
                w_i = (1/p_i) / sum_j(1/p_j). If some points are not positive,
                all points are shifted by a common offset so that every
                denominator is positive while the inverse relationship is kept.
        tenure: individual weight = tenure / total tenure.
        """
        n = len(candidates)
        if n == 0:
            return []
        if rule == "equal":
            return [1.0 / n] * n
        if rule == "score":
            points = [float(emp["score"]) for emp in candidates]
            min_point = min(points)
            if min_point <= 0:
                offset = 1.0 - min_point
                points = [p + offset for p in points]
            inverse = [1.0 / p for p in points]
            total = sum(inverse)
            return [value / total for value in inverse]
        if rule == "tenure":
            values = [max(emp["tenure"], 0) for emp in candidates]
            total = sum(values)
            if total <= 0:
                return [1.0 / n] * n
            return [value / total for value in values]
        raise ValueError(f"未知的权重规则: {rule}")

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate(employees, prizes):
        if not employees:
            raise ValueError("员工名单为空。")
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段: {key}")
        if not prizes:
            raise ValueError("至少需要配置一个奖项。")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"奖项数量不能超过 {MAX_PRIZES} 个。")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项记录缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"奖项“{prize['name']}”的数量必须为正整数。")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"奖项“{prize['name']}”的权重规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项“{prize['name']}”的重复中奖设置必须为布尔值。")
