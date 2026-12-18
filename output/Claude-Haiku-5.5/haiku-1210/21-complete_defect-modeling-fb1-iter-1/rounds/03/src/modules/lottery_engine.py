"""Lottery execution using weighted random sampling (Algorithm A-Res)."""
import heapq
import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize draws without user input.

    Weighted sampling uses A-Res: each candidate i with normalized weight w_i receives
    key = u_i ** (1 / w_i), where u_i is uniform in (0, 1]. The k candidates with the
    largest keys are selected. The log form log(u_i) / w_i is used for numerical stability;
    it preserves the same ordering.

    Repeat-win rule: winners of a prize whose allow_duplicate is False are removed from the
    candidate pool for all subsequent prizes. Winners of prizes with allow_duplicate True
    are not removed from the pool.
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()
        self.status = "idle"
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns dict mapping prize name -> list of winning employee dicts (in draw order).
        A prize whose draw is terminated due to insufficient candidates maps to [].
        """
        self._validate_inputs(employees, prizes)
        self.status = "running"
        self.started_at = datetime.now()
        results = {}
        removed_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)
            candidates = [e for e in employees if e["employee_id"] not in removed_ids]
            winners = self._draw_prize(candidates, prize)
            if winners is None:
                print(f"Not enough candidates left for {name}; the draw for this prize has been terminated.",
                      flush=True)
                results[name] = []
                continue
            if not prize["allow_duplicate"]:
                for winner in winners:
                    removed_ids.add(winner["employee_id"])
            results[name] = winners
        self.status = "completed"
        self.completed_at = datetime.now()
        return results

    def _draw_prize(self, candidates, prize):
        quantity = prize["quantity"]
        weighted = self._normalized_weights(candidates, prize["weight_rule"])
        if len(weighted) < quantity:
            return None
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait)
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res_sample(weighted, quantity)
        finally:
            timer.cancel()
        return [candidates[idx] for idx in selected]

    def _print_wait(self):
        print(self.WAIT_MESSAGE, flush=True)

    def _normalized_weights(self, candidates, weight_rule):
        """Return list of (candidate index, normalized weight) for candidates with positive weight."""
        if weight_rule == "equal":
            raw = [(i, 1.0) for i in range(len(candidates))]
        elif weight_rule == "score":
            raw = [(i, float(e["score"])) for i, e in enumerate(candidates)]
        else:
            raw = [(i, float(e["tenure"])) for i, e in enumerate(candidates)]
        raw = [(i, w) for i, w in raw if w > 0]
        total = sum(w for _, w in raw)
        if total <= 0:
            return []
        # individual weight = individual metric value / total metric value
        return [(i, w / total) for i, w in raw]

    def _a_res_sample(self, weighted, k):
        """A-Res weighted sampling without replacement. Returns k candidate indices."""
        keyed = []
        for idx, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight    # ordering equivalent to u ** (1 / weight)
            keyed.append((key, idx))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [idx for _, idx in top]

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not isinstance(employees, list):
            raise ValueError("employees must be a list of dicts.")
        for e in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in e:
                    raise ValueError(f"employee is missing key '{key}'.")
        if not isinstance(prizes, list):
            raise ValueError("prizes must be a list of dicts.")
        names = set()
        for p in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in p:
                    raise ValueError(f"prize is missing key '{key}'.")
            if p["name"] in names:
                raise ValueError(f"duplicate prize name '{p['name']}'.")
            names.add(p["name"])
            q = p["quantity"]
            if isinstance(q, bool) or not isinstance(q, int) or q <= 0:
                raise ValueError(f"quantity of prize '{p['name']}' must be a positive integer.")
            if p["weight_rule"] not in LotteryEngine.VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight_rule for prize '{p['name']}'.")
            if not isinstance(p["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate of prize '{p['name']}' must be a boolean.")
