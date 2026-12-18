"""Lottery execution engine using the A-Res weighted random sampling algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs weighted lottery draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
    REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")

    def __init__(self):
        pass

    # ------------------------------------------------------------ public API
    def execute_lottery(self, employees, prizes):
        """Execute all prizes in order and return {prize name: [employee, ...]}.

        Winners remain in the employee list for subsequent prizes. For a prize
        with allow_duplicate False, anyone who already won an earlier prize is
        excluded from that prize's candidate pool.
        If a prize has too few candidates, its list is empty and a prompt is printed.
        """
        self._validate_inputs(employees, prizes)

        results = {}
        won_indices = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            selected = self._draw_with_progress(employees, prize, won_indices)
            if selected is None:
                print(f"候选人不足，奖项「{name}」的抽奖已终止。")
                results[name] = []
                continue

            won_indices.update(selected)
            results[name] = [employees[i] for i in selected]
            print(f"{name} 抽取完成，共 {len(selected)} 人中奖。")

        return results

    # ------------------------------------------------------------- internals
    def _draw_with_progress(self, employees, prize, won_indices):
        """Draw one prize, showing a wait notice if it takes longer than 3 seconds."""
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._draw_prize(employees, prize, won_indices)
        finally:
            timer.cancel()

    def _draw_prize(self, employees, prize, won_indices):
        """A-Res weighted sampling without replacement within a single prize.

        For each candidate i, draw u_i uniform in (0, 1) and compute
        key_i = u_i ** (1 / w_i), where w_i is the normalized weight. The top-k
        keys are selected. Keys are compared in log space, log(u_i) / w_i, which
        preserves the ordering of u_i ** (1 / w_i) and avoids underflow.
        Candidates with zero weight are never selected.
        Returns a list of employee indices, or None if candidates are insufficient.
        """
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        allow_duplicate = prize["allow_duplicate"]

        pool = [
            index
            for index in range(len(employees))
            if allow_duplicate or index not in won_indices
        ]
        weights = self._normalized_weights(employees, pool, rule)

        keyed = []
        for index, weight in zip(pool, weights):
            u = self._uniform_open()
            if weight <= 0:
                continue
            keyed.append((math.log(u) / weight, index))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    @staticmethod
    def _uniform_open():
        """Return a uniform random number in the open interval (0, 1)."""
        while True:
            u = random.random()
            if u > 0.0:
                return u

    def _normalized_weights(self, employees, pool, rule):
        """Compute normalized individual weights for the candidate pool."""
        if not pool:
            return []
        if rule == "equal":
            raw = [1.0] * len(pool)
        elif rule == "score":
            # Inversely proportional to participation points.
            # Points are floored at 1 so that zero points do not cause division by zero.
            raw = [1.0 / max(employees[i]["score"], 1) for i in pool]
        else:
            # Proportional to tenure: weight = individual tenure / total tenure.
            raw = [float(employees[i]["tenure"]) for i in pool]

        total = sum(raw)
        if total <= 0:
            return [1.0 / len(pool)] * len(pool)
        return [value / total for value in raw]

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        if not prizes:
            raise ValueError("未配置任何奖项。")
        if len(prizes) > 5:
            raise ValueError("奖项数量不能超过 5 个。")

        for employee in employees:
            for key in self.REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"员工数据缺少字段：{key}")

        names = set()
        for prize in prizes:
            for key in self.REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"奖项数据缺少字段：{key}")
            name = prize["name"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError("奖项名称不能为空。")
            if name in names:
                raise ValueError(f"奖项名称必须唯一：{name}")
            names.add(name)
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项「{name}」的数量必须为正整数。")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"奖项「{name}」的加权规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项「{name}」的重复中奖设置必须为布尔值。")
