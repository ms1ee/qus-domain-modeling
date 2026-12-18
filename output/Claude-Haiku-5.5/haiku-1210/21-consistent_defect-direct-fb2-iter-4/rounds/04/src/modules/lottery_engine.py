"""Weighted random sampling draw engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")
WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Executes prize draws without user input."""

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in the given order.

        Returns a dict mapping prize name to the list of winning employee dicts.
        Winners always remain in the candidate pool for subsequent prizes.
        If a prize has allow_duplicate == False, people who already won an earlier
        prize are excluded from it. Within one prize, A-Res selects without
        replacement. If a prize lacks enough eligible candidates, its draw is
        terminated and it maps to an empty list.
        """
        self._validate(employees, prizes)
        results = {}
        previous_winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            timer = threading.Timer(WAIT_NOTICE_SECONDS, self._print_wait_notice)
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_prize(employees, prize, previous_winner_ids)
            finally:
                timer.cancel()

            if winners is None:
                print(f"候选人不足，奖项「{name}」抽奖已终止。")
                results[name] = []
                continue

            results[name] = [dict(w) for w in winners]
            previous_winner_ids.update(w["employee_id"] for w in winners)
        return results

    def _draw_prize(self, employees, prize, excluded_ids):
        quantity = prize["quantity"]
        if prize["allow_duplicate"]:
            pool = list(employees)
        else:
            pool = [e for e in employees if e["employee_id"] not in excluded_ids]

        weights = self._compute_weights(pool, prize["weight_rule"])
        # Zero-weight candidates have zero selection probability and are not eligible.
        candidates = [e for e, w in zip(pool, weights) if w > 0.0]
        weights = [w for w in weights if w > 0.0]

        if len(candidates) < quantity:
            return None

        keyed = []
        for idx, weight in enumerate(weights):
            u = random.random()  # u in [0, 1)
            # A-Res key = u^(1/w). Compare in log space: log(u)/w, larger is better.
            log_u = math.log(u) if u > 0.0 else -math.inf
            keyed.append((log_u / weight, -idx))
        # Ties are broken by lower index (-idx is larger for smaller idx).
        top = heapq.nlargest(quantity, keyed)
        return [candidates[-idx] for _, idx in top]

    @staticmethod
    def _compute_weights(candidates, rule):
        n = len(candidates)
        if n == 0:
            return []
        if rule == "equal":
            raw = [1.0] * n
        elif rule == "score":
            # Inversely proportional to participation points: metric = 1 / points.
            # Points below 1 are treated as 1 to avoid division by zero.
            raw = [1.0 / max(e["score"], 1) for e in candidates]
        else:
            # Proportional to length of employment.
            raw = [float(max(e["tenure"], 0)) for e in candidates]

        total = sum(raw)
        if total <= 0:
            return [1.0 / n] * n
        return [r / total for r in raw]

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...")

    @staticmethod
    def _validate(employees, prizes):
        if not employees:
            raise ValueError("员工名单为空。")
        if not prizes:
            raise ValueError("未配置奖项。")
        for emp in employees:
            for key in REQUIRED_EMPLOYEE_KEYS:
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段: {key}")
        names = set()
        for prize in prizes:
            for key in REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"奖项记录缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError("奖项名称必须唯一。")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("奖品数量必须为正整数。")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError("权重规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("是否允许重复中奖必须为布尔值。")
