"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

from modules.models import WEIGHT_RULES

WAIT_NOTICE_SECONDS = 3.0
MAX_PRIZES = 5


class LotteryEngine:
    ALGORITHM = "A-Res"

    def __init__(self, rng=None, wait_notice_seconds=WAIT_NOTICE_SECONDS):
        # Default to the global random module so that random.seed() and
        # patches of random.random() apply to the draw.
        self._rng = rng if rng is not None else random
        self._wait_notice_seconds = wait_notice_seconds
        self.algorithm = self.ALGORITHM

    def execute_lottery(self, employees, prizes) -> dict:
        """Runs the draw without user input.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate
                (prizes are drawn in list order).

        Repeat-win rule: winners of a prize whose allow_duplicate is False are
        removed from the candidate pool of all subsequent prizes. Winners of a
        prize whose allow_duplicate is True remain eligible.

        Returns an ordered dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            pool = self._candidate_pool(employees, rule, excluded_ids)
            if len(pool) < quantity:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(needed {quantity}, available {len(pool)}). "
                    f"Draw for this prize has been terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            timer = threading.Timer(self._wait_notice_seconds, self._print_wait_notice)
            timer.daemon = True
            timer.start()
            try:
                winners = self._a_res(pool, quantity, rule)
            finally:
                timer.cancel()

            results[name] = winners
            if not prize["allow_duplicate"]:
                for winner in winners:
                    excluded_ids.add(winner["employee_id"])

        return results

    # ----- internals -----------------------------------------------------

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...", flush=True)

    @staticmethod
    def _candidate_pool(employees, rule, excluded_ids):
        pool = []
        for employee in employees:
            if employee["employee_id"] in excluded_ids:
                continue
            if LotteryEngine._weight(employee, rule) <= 0:
                continue
            pool.append(employee)
        return pool

    @staticmethod
    def _weight(employee, rule):
        """Raw weight. Normalization (w_i / sum w) does not change A-Res ordering."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则：{rule}")

    def _a_res(self, pool, k, rule):
        """Efraimidis-Spirakis A-Res: key_i = u_i^(1/w_i); keep the k largest keys.

        Computed in log space (log(key_i) = log(u_i) / w_i) to avoid underflow.
        """
        keyed = []
        for employee in pool:
            weight = self._weight(employee, rule)
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("至少需要配置一个奖项")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"最多只能配置{MAX_PRIZES}个奖项")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项数量必须为正整数：{prize['name']}")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"权重规则无效：{prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"是否允许重复中奖必须为布尔值：{prize['name']}")
