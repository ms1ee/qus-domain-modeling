"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading
from typing import Dict, List, Optional

from modules.rule_config import RuleConfig


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng: Optional[random.Random] = None) -> None:
        self._rng = rng or random.Random()

    def execute_lottery(self, employees: List[Dict], prizes: List[Dict]) -> Dict[str, List[Dict]]:
        """Draw prizes in the given order.

        employee: {"name", "employee_id", "score", "tenure"}
        prize: {"name", "quantity", "weight_rule", "allow_duplicate"}

        Winners always remain in the candidate pool: every prize is drawn from
        the full employee list, so earlier winners stay eligible for later prizes.
        - allow_duplicate=False: the prize's items are drawn without replacement
          (an employee wins this prize at most once).
        - allow_duplicate=True: the prize's items are drawn with replacement
          (the same employee may win more than one item of this prize).
        If the prize cannot be filled (fewer employees than items when repeats
        are not allowed, or empty pool), the draw for that prize is terminated
        with an empty winner list and a prompt is shown.

        Returns an ordered dict: prize name -> list of winning employees.
        """
        self._validate_prizes(prizes)
        results: Dict[str, List[Dict]] = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            weight_rule = prize["weight_rule"]
            allow_duplicate = prize["allow_duplicate"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            candidates = list(employees)  # winners always remain in the pool

            if not candidates or (not allow_duplicate and len(candidates) < quantity):
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"have {len(candidates)}. Draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            notice = self._start_wait_notice()
            try:
                if allow_duplicate:
                    selected = []
                    for _ in range(quantity):
                        picked = self._a_res_sample(candidates, 1, weight_rule)
                        if not picked:
                            break
                        selected.append(picked[0])
                else:
                    selected = self._a_res_sample(candidates, quantity, weight_rule)
            finally:
                notice.cancel()

            if len(selected) < quantity:
                print(
                    f"Not enough weighted candidates for {name}: need {quantity}, "
                    f"have {len(selected)}. Draw for this prize is terminated.",
                    flush=True,
                )
            results[name] = [dict(e) for e in selected]

        print("Draw completed.", flush=True)
        return results

    # ----------------------------------------------------------------- helpers
    def _start_wait_notice(self) -> threading.Timer:
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait...", flush=True),
        )
        timer.daemon = True
        timer.start()
        return timer

    def _validate_prizes(self, prizes: List[Dict]) -> None:
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("Quantity must be a positive integer.")
            if prize["weight_rule"] not in RuleConfig.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")

    def compute_weights(self, candidates: List[Dict], weight_rule: str) -> List[float]:
        """Normalized weights so that each weight = individual metric / total metric.

        equal:  1 / n for everyone.
        score:  inversely proportional to points: individual = (1/points) / sum(1/points).
                Points below 1 are treated as 1 to avoid division by zero.
        tenure: tenure / total tenure.
        """
        n = len(candidates)
        if n == 0:
            return []
        if weight_rule == "equal":
            raw = [1.0] * n
        elif weight_rule == "score":
            raw = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        elif weight_rule == "tenure":
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        total = sum(raw)
        if total <= 0:
            return [1.0 / n] * n
        return [value / total for value in raw]

    def _a_res_sample(self, candidates: List[Dict], k: int, weight_rule: str) -> List[Dict]:
        """Efraimidis-Spirakis A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w), u ~ U(0,1]; the k largest keys are selected.
        Computed in log space as log(u)/w to avoid numerical underflow.
        """
        weights = self.compute_weights(candidates, weight_rule)
        keyed = []
        for employee, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
