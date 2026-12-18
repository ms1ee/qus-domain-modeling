"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs prize draws in order without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        Returns a dict mapping prize name to a list of winner employee dicts.
        A prize that cannot be fully drawn is reported and maps to an empty list.
        """
        if not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        results = {}
        blocked = set()   # indices of winners of prizes that disallow repeats
        won = set()       # indices of all winners so far
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])
            if rule not in self.VALID_RULES:
                raise ValueError(f"无效的权重规则：{rule}")
            if quantity <= 0:
                raise ValueError(f"奖项数量必须为正整数：{name}")

            print(f"Drawing {name} ({position}/{total})...")
            candidates = self._candidates(len(employees), blocked, won, allow_duplicate)
            weights = self._weights(employees, candidates, rule)

            if len(weights) < quantity:
                print(f"Warning: not enough candidates for '{name}' "
                      f"(needed {quantity}, available {len(weights)}). "
                      f"The draw for this prize has been terminated.")
                results[name] = []
                continue

            winners = self._draw_with_progress(weights, quantity)
            for idx in winners:
                won.add(idx)
                if not allow_duplicate:
                    blocked.add(idx)
            results[name] = [dict(employees[i]) for i in winners]
        return results

    @staticmethod
    def _candidates(n, blocked, won, allow_duplicate):
        """Indices eligible for the current prize.

        Winners of any non-repeatable prize are removed from the pool. A prize that
        disallows repeats additionally excludes everyone who has already won.
        """
        eligible = []
        for i in range(n):
            if i in blocked:
                continue
            if not allow_duplicate and i in won:
                continue
            eligible.append(i)
        return eligible

    @staticmethod
    def _weights(employees, candidates, rule):
        """Return normalized positive weights {index: weight} for the candidates."""
        if rule == "equal":
            return {i: 1.0 for i in candidates}
        key = "score" if rule == "score" else "tenure"
        raw = {i: float(employees[i][key]) for i in candidates}
        total = sum(raw.values())
        if total <= 0:
            return {}
        # individual weight = individual metric value / total metric value
        return {i: v / total for i, v in raw.items() if v > 0}

    def _draw_with_progress(self, weights, quantity):
        """Run the A-Res sampling and show a wait message if it takes too long."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(weights, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, weights, quantity):
        """Algorithm A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Implemented in log-space (log(u) / w) to avoid numerical underflow; the
        ordering of keys is identical to the original formulation.
        """
        keyed = []
        for idx in sorted(weights):
            w = weights[idx]
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / w, idx))
        keyed.sort(reverse=True)
        return [idx for _, idx in keyed[:quantity]]
