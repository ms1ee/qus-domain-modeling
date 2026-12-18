"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
import time
from typing import Any, Callable, Dict, List

# Canonical names from the Interface, plus PRD aliases.
WEIGHT_RULE_ALIASES = {
    "equal": "equal",
    "uniform": "equal",
    "score": "score",
    "points": "score",
    "tenure": "tenure",
}
VALID_WEIGHT_RULES = tuple(WEIGHT_RULE_ALIASES.keys())

SLOW_DRAW_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Executes multi-prize weighted draws without user input."""

    SLOW_DRAW_SECONDS = 3.0

    def __init__(self, rng=None):
        # Default to the global random module so that random.seed() controls draws.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees: List[Dict[str, Any]],
                        prizes: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Run the draw for each prize in order.

        employee: {"name", "employee_id", "score", "tenure"}
        prize: {"name", "quantity", "weight_rule", "allow_duplicate"}

        Repeat-winner rules:
          - Anyone who won a prize with allow_duplicate=False is removed from the
            candidate pool of every subsequent prize.
          - If the current prize has allow_duplicate=False, everyone who won any
            earlier prize is removed from its candidate pool.
        Within a single prize, no employee is selected twice.

        If not enough candidates remain for a prize, that prize's draw is terminated
        (empty list) and a prompt is printed.

        Returns a dict mapping prize name to the list of winners (in prize order).
        """
        self._validate_prizes(prizes)
        results: Dict[str, List[Dict[str, Any]]] = {}
        all_winner_ids = set()        # winners of any earlier prize
        no_repeat_winner_ids = set()  # winners of earlier prizes with allow_duplicate=False
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = WEIGHT_RULE_ALIASES[prize["weight_rule"]]
            print(f"Drawing {name} ({index}/{total})...")

            excluded = set(no_repeat_winner_ids)
            if not prize["allow_duplicate"]:
                excluded |= all_winner_ids

            pool = [e for e in employees if str(e["employee_id"]) not in excluded]

            eligible = [e for e in pool if self._weight(e, rule) > 0]
            if len(eligible) < quantity:
                print(f"候选人数不足，奖项「{name}」抽奖已终止："
                      f"需要 {quantity} 人，仅剩 {len(eligible)} 名候选人。")
                results[name] = []
                continue

            winners = self._timed(lambda: self._a_res_sample(eligible, quantity, rule))
            results[name] = winners

            winner_ids = {str(w["employee_id"]) for w in winners}
            all_winner_ids.update(winner_ids)
            if not prize["allow_duplicate"]:
                no_repeat_winner_ids.update(winner_ids)
            print(f"Finished drawing {name}: {len(winners)} winner(s).")

        return results

    def _timed(self, func: Callable[[], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        """Run a draw; show a waiting message if it takes longer than 3 seconds.

        The message is shown once per draw, either by a timer while the draw is
        still running or after the draw if its measured duration exceeded 3 seconds.
        """
        shown = threading.Event()
        lock = threading.Lock()

        def notify():
            with lock:
                if not shown.is_set():
                    shown.set()
                    print(SLOW_DRAW_MESSAGE)

        timer = threading.Timer(self.SLOW_DRAW_SECONDS, notify)
        timer.daemon = True
        wall_start = time.time()
        perf_start = time.perf_counter()
        timer.start()
        try:
            result = func()
        finally:
            timer.cancel()
        elapsed = max(time.time() - wall_start, time.perf_counter() - perf_start)
        if elapsed > self.SLOW_DRAW_SECONDS:
            notify()
        return result

    def _a_res_sample(self, candidates: List[Dict[str, Any]], k: int,
                      rule: str) -> List[Dict[str, Any]]:
        """Algorithm A-Res: key_i = u_i^(1/w_i); keep the k largest keys.

        Computed in log space as log(u_i) / w_i, which preserves the ordering.
        """
        keyed = []
        for emp in candidates:
            weight = self._weight(emp, rule)
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, emp))
        keyed.sort(key=lambda kv: kv[0], reverse=True)
        return [dict(emp) for _, emp in keyed[:k]]

    @staticmethod
    def _weight(employee: Dict[str, Any], rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则：{rule}")

    @staticmethod
    def _validate_prizes(prizes: List[Dict[str, Any]]) -> None:
        if not prizes:
            raise ValueError("至少需要一个奖项")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项配置缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称必须唯一：{prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项数量必须为正整数：{prize['name']}")
            if prize["weight_rule"] not in WEIGHT_RULE_ALIASES:
                raise ValueError(f"无效的权重规则：{prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"是否允许重复中奖必须为布尔值：{prize['name']}")
