"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading
import time


class LotteryEngine:
    """Runs the lottery draw without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Execute the draw in prize order.

        employee: {"name", "employee_id", "score", "tenure"}
        prize: {"name", "quantity", "weight_rule", "allow_duplicate"}

        Winners remain in the pool. A prize with allow_duplicate=False excludes
        employees who already won an earlier prize in this draw.
        Returns {prize name: [winning employee objects from the input list]}.
        """
        results: dict[str, list[dict]] = {}
        winner_ids: set[str] = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            allow_duplicate = prize["allow_duplicate"]
            if rule not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                e for e in employees
                if allow_duplicate or e["employee_id"] not in winner_ids
            ]
            if quantity <= 0 or len(candidates) < quantity:
                print(
                    f"Warning: not enough candidates for '{name}' "
                    f"(required {quantity}, available {len(candidates)}). "
                    f"The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._run_timed_draw(candidates, quantity, rule)
            results[name] = winners
            winner_ids.update(w["employee_id"] for w in winners)

        return results

    def _run_timed_draw(self, candidates: list[dict], quantity: int, rule: str) -> list[dict]:
        """Run one draw and show the wait message if it takes longer than 3 seconds.

        A background timer shows the message while the draw is still running.
        After the draw, the elapsed time is also checked (using both wall-clock
        and performance counters) so the message is shown whenever the draw
        exceeded the threshold. It is printed at most once.
        """
        lock = threading.Lock()
        state = {"shown": False}

        def show_wait_message() -> None:
            with lock:
                if not state["shown"]:
                    state["shown"] = True
                    print(self.WAIT_MESSAGE, flush=True)

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, show_wait_message)
        timer.daemon = True
        wall_start = time.time()
        perf_start = time.perf_counter()
        timer.start()
        try:
            winners = self._weighted_sample(candidates, quantity, rule)
        finally:
            timer.cancel()
        elapsed = max(time.time() - wall_start, time.perf_counter() - perf_start)
        if elapsed > self.WAIT_THRESHOLD_SECONDS:
            show_wait_message()
        return winners

    def _compute_weights(self, candidates: list[dict], rule: str) -> list[float]:
        """Normalized weights for the candidate pool."""
        n = len(candidates)
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / max(e["score"], 1) for e in candidates]
        elif rule == "tenure":
            # Probability proportional to length of employment.
            metrics = [float(max(e["tenure"], 0)) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")
        total = sum(metrics)
        if total <= 0:
            return [1.0 / n] * n
        return [m / total for m in metrics]

    def _weighted_sample(self, candidates: list[dict], quantity: int, rule: str) -> list[dict]:
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Computed in log space: log(key_i) = log(u_i) / w_i, which preserves ordering.
        """
        weights = self._compute_weights(candidates, rule)
        keys = []
        for weight in weights:
            u = 1.0 - self._rng.random()  # u in (0, 1]
            if weight <= 0:
                keys.append(-math.inf)
            else:
                keys.append(math.log(u) / weight)
        order = sorted(range(len(candidates)), key=lambda i: keys[i], reverse=True)
        return [candidates[i] for i in order[:quantity]]
