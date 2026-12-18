"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import sys
import threading
import time
from datetime import datetime
from typing import Callable, Optional

WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_ALIASES = {
    "equal": "equal",
    "uniform": "equal",
    "score": "score",
    "points": "score",
    "tenure": "tenure",
}
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")


class LotteryEngine:
    """Runs prize draws without user input.

    Weighted sampling uses the A-Res algorithm (Efraimidis & Spirakis):
    each candidate with weight w gets key = u ** (1 / w), where u is uniform
    in (0, 1); the candidates with the largest keys are selected. The
    logarithmic form log(u) / w is used, which gives the same ordering and
    avoids numerical underflow.
    """

    ALGORITHM = "A-Res"
    MAX_PRIZES = 5
    PROGRESS_DELAY_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    MIN_WEIGHT = 1e-300  # keeps log(u) / w finite for zero weights

    def __init__(self, rng=None, output: Optional[Callable[[str], None]] = None):
        # rng: optional random-number source with a .random() method.
        # When not given, the module-level random generator is used.
        self._rng = rng
        self._output = output if output is not None else print
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        self.last_results: dict[str, list[dict]] = {}
        self._wait_notified = False
        self._notify_lock = threading.Lock()

    def _uniform(self) -> float:
        """Uniform random number in (0, 1)."""
        source = self._rng if self._rng is not None else random
        u = source.random()
        if u <= 0.0:
            u = sys.float_info.min
        return u

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw all prizes in order.

        Winners remain in the candidate pool for subsequent prizes unless the
        later prize disallows repeated wins (allow_duplicate=False), in which
        case people who already won an earlier prize are automatically
        excluded from that prize. If there are not enough candidates left for
        a prize, that draw is terminated and an empty list is stored for it.

        Returns an ordered dict: prize name -> list of winning employee dicts.
        """
        normalized = self._validate(employees, prizes)
        self.started_at = datetime.now()
        results: dict[str, list[dict]] = {}
        previous_winner_ids: set[str] = set()
        total = len(normalized)

        for position, prize in enumerate(normalized, start=1):
            name = prize["name"]
            self._output(f"Drawing {name} ({position}/{total})...")

            if prize["allow_duplicate"]:
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in previous_winner_ids]

            quantity = prize["quantity"]
            if len(pool) < quantity:
                self._output(
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"have {len(pool)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._run_with_progress(
                self._weighted_sample, pool, quantity, prize["weight_rule"]
            )
            results[name] = winners
            previous_winner_ids.update(w["employee_id"] for w in winners)

        self.completed_at = datetime.now()
        self.last_results = results
        return results

    # ----------------------------------------------------------- internals
    def _notify_wait_once(self) -> None:
        with self._notify_lock:
            if self._wait_notified:
                return
            self._wait_notified = True
        self._output(self.WAIT_MESSAGE)

    def _run_with_progress(self, func, *args):
        """Show a waiting message if a single draw takes longer than the threshold.

        The message is shown from a timer while the draw is still running and,
        if the draw finished later than the threshold, once after it completes.
        """
        self._wait_notified = False
        timer = threading.Timer(self.PROGRESS_DELAY_SECONDS, self._notify_wait_once)
        timer.daemon = True
        started = time.perf_counter()
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()
            elapsed = time.perf_counter() - started
            if elapsed > self.PROGRESS_DELAY_SECONDS:
                self._notify_wait_once()

    def _weighted_sample(self, pool: list[dict], quantity: int, weight_rule: str) -> list[dict]:
        weights = self._compute_weights(pool, weight_rule)
        keys = []
        for weight in weights:
            u = self._uniform()
            # A-Res key = u ** (1 / w); compare in log space: log(u) / w.
            keys.append(math.log(u) / weight)
        top_indices = heapq.nlargest(quantity, range(len(pool)), key=keys.__getitem__)
        return [pool[i] for i in top_indices]

    def _compute_weights(self, pool: list[dict], weight_rule: str) -> list[float]:
        n = len(pool)
        if weight_rule == "equal":
            raw = [1.0] * n
        elif weight_rule == "score":
            # Inversely proportional to participation points (0 points treated as 1).
            raw = [1.0 / max(e["score"], 1) for e in pool]
        else:
            # Proportional to length of employment.
            raw = [float(max(e["tenure"], 0)) for e in pool]

        total = sum(raw)
        if total <= 0:
            return [1.0 / n] * n
        # weight = individual metric value / total metric value
        weights = []
        for value in raw:
            weight = value / total
            weights.append(weight if weight > 0 else self.MIN_WEIGHT)
        return weights

    def _validate(self, employees: list[dict], prizes: list[dict]) -> list[dict]:
        """Validate inputs and return normalized prize dicts."""
        if not employees:
            raise ValueError("The employee list is empty.")
        for employee in employees:
            missing = [key for key in REQUIRED_EMPLOYEE_KEYS if key not in employee]
            if missing:
                raise ValueError(f"Employee record missing keys: {missing}")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")

        normalized = []
        names = set()
        for prize in prizes:
            if "name" not in prize or "quantity" not in prize:
                raise ValueError("Prize configuration must include 'name' and 'quantity'.")
            name = prize["name"]
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)

            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")

            rule_text = str(prize.get("weight_rule", "equal")).strip().lower()
            if rule_text not in WEIGHT_RULE_ALIASES:
                raise ValueError(f"Unknown weight rule: {prize.get('weight_rule')}")

            normalized.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": WEIGHT_RULE_ALIASES[rule_text],
                "allow_duplicate": bool(prize.get("allow_duplicate", False)),
            })
        return normalized
