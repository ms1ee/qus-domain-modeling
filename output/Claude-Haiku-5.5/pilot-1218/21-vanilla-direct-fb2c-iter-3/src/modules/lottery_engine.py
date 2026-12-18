"""Weighted lottery execution using the A-Res algorithm."""

import math
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs prize draws without any user input."""

    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns an ordered dict mapping prize name to the list of winning employees.
        A prize whose draw cannot be satisfied maps to an empty list.
        """
        results = {}
        excluded_ids = set()
        total_prizes = len(prizes)

        for index, prize in enumerate(prizes, 1):
            self._validate_prize(prize)
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total_prizes})...", flush=True)

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            if quantity > len(candidates):
                print(
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            winners = self._draw_one(candidates, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    # ------------------------------------------------------------ internals
    @staticmethod
    def _validate_prize(prize):
        quantity = prize.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError(f"Invalid quantity for prize '{prize.get('name')}'.")
        if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
            raise ValueError(f"Invalid weight rule for prize '{prize.get('name')}'.")

    def _draw_one(self, candidates, prize):
        weights = self._compute_weights(candidates, prize["weight_rule"])
        notice = threading.Timer(self.WAIT_NOTICE_SECONDS, self._print_wait_notice)
        notice.daemon = True
        notice.start()
        try:
            return self._a_res_sample(candidates, weights, prize["quantity"])
        finally:
            notice.cancel()

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...", flush=True)

    @staticmethod
    def _compute_weights(candidates, rule):
        if rule == "equal":
            weights = [1.0] * len(candidates)
        elif rule == "score":
            weights = [max(0.0, float(e["score"])) for e in candidates]
        else:
            weights = [max(0.0, float(e["tenure"])) for e in candidates]
        if sum(weights) <= 0:
            # Degenerate metric: fall back to uniform weighting.
            weights = [1.0] * len(candidates)
        return weights

    def _a_res_sample(self, candidates, weights, k):
        """Efficient weighted sampling without replacement (A-Res).

        Each item receives key u^(1/w) with u ~ U(0,1]; the k largest keys are
        selected. Computed in log-space as log(u)/w for numerical stability.
        Zero-weight items receive key -inf and are only chosen if necessary.
        """
        keyed = []
        for index, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:k]]
