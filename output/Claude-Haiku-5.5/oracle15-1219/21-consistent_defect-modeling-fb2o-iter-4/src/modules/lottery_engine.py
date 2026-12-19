import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_ALIASES = {
    "equal": "equal",
    "uniform": "equal",
    "uniform weighting": "equal",
    "score": "score",
    "points": "score",
    "points-based": "score",
    "points-based weighting": "score",
    "tenure": "tenure",
    "tenure-based": "tenure",
    "tenure-based weighting": "tenure",
}
MAX_PRIZES = 5
LONG_DRAW_THRESHOLD_SECONDS = 3.0


def normalize_weight_rule(rule):
    """Map a weight rule name (interface or PRD wording) to one of equal/score/tenure."""
    if isinstance(rule, str):
        key = rule.strip().lower()
        if key in WEIGHT_RULE_ALIASES:
            return WEIGHT_RULE_ALIASES[key]
    raise ValueError(f"Invalid weight rule: {rule}")


class LotteryEngine:
    """Executes multi-prize weighted random draws using the A-Res algorithm."""

    ALGORITHM_NAME = "A-Res (Weighted Random Sampling)"

    def __init__(self, rng=None):
        # Default to the global random module so that random.seed() / patching apply.
        self._rng = rng if rng is not None else random
        self.algorithm = self.ALGORITHM_NAME
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """
        Run the draw without user input.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate"
                in draw order.
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()
        results = {}
        previous_winners = set()
        total = len(prizes)
        pool_size = len(employees)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = normalize_weight_rule(prize["weight_rule"])
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            # Winners always stay in the pool; prizes that disallow repeats exclude prior winners.
            candidates = [
                idx for idx in range(pool_size)
                if prize["allow_duplicate"] or idx not in previous_winners
            ]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            chosen = self._draw_with_progress(employees, candidates, quantity, rule)
            results[name] = [employees[idx] for idx in chosen]
            previous_winners.update(chosen)

        self.completed_at = datetime.now()
        return results

    def _draw_with_progress(self, employees, candidates, quantity, rule):
        timer = threading.Timer(LONG_DRAW_THRESHOLD_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self.weighted_sample(employees, candidates, quantity, rule)
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...", flush=True)

    def weighted_sample(self, employees, candidates, quantity, rule):
        """
        A-Res weighted sampling without replacement. Returns selected employee indices.
        Candidates with positive weight are ranked by key = log(u) / w (monotonic in u ** (1 / w)).
        Zero-weight candidates are ranked below all positive-weight candidates, with random
        tie-breaking among themselves so that no candidate-order bias is introduced.
        """
        rule = normalize_weight_rule(rule)
        weights = self.compute_weights(employees, candidates, rule)
        keyed = []
        for idx, weight in zip(candidates, weights):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            if weight > 0:
                keyed.append(((1, math.log(u) / weight, 0.0), idx))
            else:
                keyed.append(((0, 0.0, self._rng.random()), idx))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [idx for _, idx in keyed[:quantity]]

    @staticmethod
    def compute_weights(employees, candidates, rule):
        """
        Individual weight = individual metric value / total metric value.
        equal : metric = 1
        score : metric = 1 / participation points (inversely proportional).
                If every candidate has positive points, the exact 1 / points is used.
                If some points are zero or negative, points are shifted so the minimum
                becomes 1 (preserving the inverse ordering) before taking the reciprocal.
        tenure: metric = length of employment in months (proportional).
        """
        rule = normalize_weight_rule(rule)
        count = len(candidates)
        if rule == "equal":
            metrics = [1.0] * count
        elif rule == "score":
            points = [employees[idx]["score"] for idx in candidates]
            min_points = min(points)
            if min_points > 0:
                metrics = [1.0 / p for p in points]
            else:
                shift = 1 - min_points
                metrics = [1.0 / (p + shift) for p in points]
        else:  # tenure
            metrics = [float(max(employees[idx]["tenure"], 0)) for idx in candidates]

        total = sum(metrics)
        if total <= 0:
            return [1.0 / count] * count
        return [metric / total for metric in metrics]

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("The employee list is empty.")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")

        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"Employee record is missing key '{key}'.")

        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {prize['name']}")
            normalize_weight_rule(prize["weight_rule"])
