"""Weighted random sampling draw engine based on the A-Res algorithm."""

import math
import random
import threading

VALID_RULES = ("equal", "score", "tenure")
WAIT_MESSAGE_DELAY_SECONDS = 3.0


class LotteryEngine:
    def __init__(self):
        self._random = random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Run the draw in prize order without user input.

        Returns a dict mapping prize name -> list of winning employee dicts.
        A prize whose draw could not be completed maps to an empty list.
        """
        results = {}
        excluded_ids = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            quantity = prize["quantity"]

            print(f"Drawing {name} ({position}/{total_prizes})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            ranked = self._rank_candidates(candidates, prize["weight_rule"])

            if len(ranked) < quantity:
                print(
                    f"Not enough candidates for '{name}': {quantity} needed, "
                    f"{len(ranked)} available. Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = ranked[:quantity]
            results[name] = winners
            print(f"'{name}' completed: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                excluded_ids.update(winner["employee_id"] for winner in winners)

        return results

    # ------------------------------------------------------------- internals
    @staticmethod
    def _validate_prize(prize):
        quantity = prize.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(f"奖项 “{prize.get('name')}” 的数量必须为正整数。")
        if prize.get("weight_rule") not in VALID_RULES:
            raise ValueError(f"奖项 “{prize.get('name')}” 的权重规则无效。")

    def _rank_candidates(self, candidates, weight_rule):
        """
        A-Res: for each candidate with weight w, draw u ~ U(0,1] and compute
        key = u^(1/w). Sorting by key descending yields the weighted sample
        without replacement. The logarithmic form ln(u)/w is ranked identically
        and avoids floating-point underflow.
        """
        weights = self._normalized_weights(candidates, weight_rule)

        timer = threading.Timer(WAIT_MESSAGE_DELAY_SECONDS, self._show_wait_message)
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee, weight in zip(candidates, weights):
                if weight <= 0:
                    continue  # zero-weight candidates can never be selected
                u = 1.0 - self._random.random()  # in (0, 1]
                key = math.log(u) / weight
                keyed.append((key, employee))
            keyed.sort(key=lambda item: item[0], reverse=True)
        finally:
            timer.cancel()

        return [employee for _, employee in keyed]

    @staticmethod
    def _normalized_weights(candidates, weight_rule):
        """individual weight = individual metric value / total metric value."""
        if weight_rule == "equal":
            raw = [1.0] * len(candidates)
        elif weight_rule == "score":
            raw = [float(e["score"]) for e in candidates]
        elif weight_rule == "tenure":
            raw = [float(e["tenure"]) for e in candidates]
        else:
            raise ValueError(f"未知的权重规则: {weight_rule}")

        total = sum(raw)
        if total <= 0:
            return [0.0] * len(raw)
        return [value / total for value in raw]

    @staticmethod
    def _show_wait_message():
        print("Drawing, please wait...")
