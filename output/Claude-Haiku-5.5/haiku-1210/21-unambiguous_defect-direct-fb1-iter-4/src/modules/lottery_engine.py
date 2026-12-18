"""Lottery execution engine using weighted random sampling (Algorithm A-Res)."""

import math
import random
import threading

MAX_PRIZES = 5
SLOW_DRAW_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


def _say(message: str) -> None:
    """Print progress without letting encoding problems abort a draw."""
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("ascii", "replace").decode("ascii"))


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    def __init__(self, slow_threshold: float = SLOW_DRAW_THRESHOLD_SECONDS, rng=None):
        self._slow_threshold = slow_threshold
        # Use the global random module by default so random.seed()/mocking apply.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw prizes in order. Returns {prize name: [winning employee dicts]}."""
        self._validate_prizes(prizes)
        results: dict[str, list[dict]] = {}
        pool = list(employees)
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            _say(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_with_notice(pool, prize)

            if winners is None:
                available = len(self._candidates(pool, prize["weight_rule"]))
                _say(
                    f"Not enough candidates for {name}: requested {prize['quantity']}, "
                    f"available {available}. The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                # Remove by object identity so duplicate IDs never affect other people.
                won = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in won]

        _say("Draw completed.")
        return results

    # ------------------------------------------------------------ internals
    def _draw_with_notice(self, pool: list[dict], prize: dict) -> list[dict] | None:
        timer = threading.Timer(self._slow_threshold, lambda: _say("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(pool, prize)
        finally:
            timer.cancel()

    def _a_res_sample(self, pool: list[dict], prize: dict) -> list[dict] | None:
        """A-Res: key_i = u_i^(1/w_i), u_i ~ U(0,1]; keep the k largest keys.
        Computed in log space: log(key_i) = log(u_i) / w_i (monotonic, avoids underflow)."""
        quantity = prize["quantity"]
        candidates = self._candidates(pool, prize["weight_rule"])
        if len(candidates) < quantity:
            return None

        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # u in (0, 1]
            keyed.append((math.log(u) / weight, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _candidates(self, pool: list[dict], rule: str) -> list[tuple[dict, float]]:
        """Return (employee, normalized weight) for employees with positive weight."""
        if not pool:
            return []
        if rule == "equal":
            raw = [1.0] * len(pool)
        elif rule == "score":
            raw = [float(e["score"]) for e in pool]
        elif rule == "tenure":
            raw = [float(e["tenure"]) for e in pool]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(raw)
        if total <= 0:
            if rule != "equal":
                _say("All candidate metric values are zero; falling back to uniform weighting.")
            raw = [1.0] * len(pool)
            total = float(len(pool))

        # Individual weight = individual metric value / total metric value
        return [
            (employee, value / total)
            for employee, value in zip(pool, raw)
            if value > 0
        ]

    @staticmethod
    def _validate_prizes(prizes: list[dict]) -> None:
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        names: set[str] = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError(f"Invalid or duplicate prize name: {name!r}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive integer quantity.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}' must define allow_duplicate as a boolean.")
