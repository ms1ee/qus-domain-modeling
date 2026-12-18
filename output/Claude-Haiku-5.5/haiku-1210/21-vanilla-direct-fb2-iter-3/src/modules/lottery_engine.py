"""Lottery execution using the A-Res weighted random sampling algorithm."""

import heapq
import math
import random
import threading
from functools import partial
from operator import itemgetter


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    VALID_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None, output_func=print):
        self._rng = rng if rng is not None else random.Random()
        self._print = output_func

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            self._print("Drawing {} ({}/{})...".format(name, position, total))

            eligible = []
            weights = []
            for emp in employees:
                if emp["employee_id"] in excluded_ids:
                    continue
                weight = self.compute_weight(emp, rule)
                if weight > 0:
                    eligible.append(emp)
                    weights.append(weight)

            if len(eligible) < quantity:
                self._print(
                    "Insufficient candidates for {}: required {}, available {}. "
                    "The draw for this prize has been terminated.".format(
                        name, quantity, len(eligible)))
                results[name] = []
                continue

            winners = self._timed_draw(self.weighted_sample, eligible, weights, quantity)
            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(winner["employee_id"] for winner in winners)
            self._print("{} draw completed: {} winner(s).".format(name, len(winners)))
        return results

    @staticmethod
    def compute_weight(employee, rule):
        """Return the raw (unnormalized) weight of an employee under the given rule.

        Normalized probabilities are individual metric / total metric, which A-Res
        realizes implicitly by sampling proportionally to these weights.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError("未知的权重规则：{}".format(rule))

    def weighted_sample(self, candidates, weights, k):
        """A-Res: draw k distinct items without replacement, proportional to weights.

        Each item receives key u^(1/w) with u ~ U(0,1]; the k largest keys are selected.
        The computation uses log(u)/w, which preserves the same ordering stably.
        """
        keyed = []
        for emp, weight in zip(candidates, weights):
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        top = heapq.nlargest(k, keyed, key=itemgetter(0))
        return [emp for _, emp in top]

    def _timed_draw(self, func, *args):
        """Run a draw and print a waiting message if it takes longer than the threshold."""
        finished = threading.Event()

        def notify():
            if not finished.is_set():
                self._print("Drawing, please wait...")

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, notify)
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            finished.set()
            timer.cancel()

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("奖项名称不能为空。")
            if name in names:
                raise ValueError("奖项名称必须唯一：{}".format(name))
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("奖项数量必须为正整数：{}".format(name))
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError("无效的权重规则：{}".format(name))
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError("allow_duplicate 必须为布尔值：{}".format(name))
