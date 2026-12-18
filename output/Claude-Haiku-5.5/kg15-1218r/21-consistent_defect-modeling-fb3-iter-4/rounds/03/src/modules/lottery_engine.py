"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")
MIN_SAMPLING_WEIGHT = 1e-12


class LotteryEngine:
    """Runs the multi-prize draw without user input.

    Weighting:
      - "equal": every candidate has the same weight.
      - "score": weight inversely proportional to participation points
                 (points below 1 are treated as 1 to avoid division by zero).
      - "tenure": weight = tenure / total tenure of the candidates
                  (uniform if every candidate has zero tenure).
    Weights are normalized (individual value / total value). Candidates whose
    normalized weight is zero are kept in the pool with a negligible floor weight.

    Winners always remain in the candidate pool for subsequent prizes; the pool
    is never reduced. If the pool has fewer members than a prize quantity, that
    prize's draw is terminated (empty list) and a message is recorded in `messages`.

    allow_duplicate False: each prize is drawn without replacement with the A-Res
    algorithm, so one employee wins a given prize at most once.
    allow_duplicate True: repeated wins of the same prize are allowed; draws are made
    with replacement using the same normalized weights.

    The returned winners are the original employee dicts. Sampling details
    (weight, A-Res key, draw sequence, time) are kept in `draw_details`, keyed by
    prize name.
    """

    def __init__(self):
        self.progress_listener = None
        self.messages = []
        self.draw_details = {}
        self.status = "PENDING"
        self.started_at = None
        self.completed_at = None
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw. Returns dict mapping prize name -> list of winning employee dicts (in prize order)."""
        self._validate_inputs(employees, prizes)
        self.messages = []
        self.draw_details = {}
        self.status = "RUNNING"
        self.started_at = datetime.now()
        results = {}
        sequence = 0
        terminated = False
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._notify(f"Drawing {prize['name']} ({index}/{total})...")
            timer = threading.Timer(WAIT_NOTICE_SECONDS, self._notify, args=(WAIT_MESSAGE,))
            timer.daemon = True
            timer.start()
            try:
                winners, details, message = self._draw_prize(employees, prize, sequence)
            finally:
                timer.cancel()
            if winners is None:
                terminated = True
                self.messages.append(message)
                self._notify(f"Notice: {message}")
                results[prize["name"]] = []
                self.draw_details[prize["name"]] = []
                continue
            sequence += len(winners)
            results[prize["name"]] = winners
            self.draw_details[prize["name"]] = details
        self.status = "TERMINATED" if terminated else "COMPLETED"
        self.completed_at = datetime.now()
        return results

    def _draw_prize(self, employees, prize, start_sequence):
        """Draw one prize. Returns (winners, details, None) or (None, None, reason)."""
        quantity = prize["quantity"]
        allow_duplicate = bool(prize["allow_duplicate"])
        if not allow_duplicate and len(employees) < quantity:
            return None, None, (
                f"Draw for '{prize['name']}' terminated: {len(employees)} candidate(s) "
                f"in the pool, {quantity} required."
            )
        weights = self.compute_weights(employees, prize["weight_rule"])
        weights = [max(weight, MIN_SAMPLING_WEIGHT) for weight in weights]
        won_time = datetime.now()
        winners = []
        details = []
        if allow_duplicate:
            chosen = self._rng.choices(range(len(employees)), weights=weights, k=quantity)
            for offset, idx in enumerate(chosen, start=1):
                winners.append(employees[idx])
                details.append(
                    {
                        "employee_id": employees[idx]["employee_id"],
                        "weight": weights[idx],
                        "a_res_key": None,
                        "draw_sequence": start_sequence + offset,
                        "won_at": won_time,
                    }
                )
            return winners, details, None
        keyed = []
        for idx, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight  # log of u^(1/w); larger key means higher priority
            keyed.append((key, idx, weight))
        keyed.sort(key=lambda item: item[0], reverse=True)
        for offset, (key, idx, weight) in enumerate(keyed[:quantity], start=1):
            winners.append(employees[idx])
            details.append(
                {
                    "employee_id": employees[idx]["employee_id"],
                    "weight": weight,
                    "a_res_key": math.exp(key),
                    "draw_sequence": start_sequence + offset,
                    "won_at": won_time,
                }
            )
        return winners, details, None

    @staticmethod
    def compute_weights(candidates, weight_rule):
        """Return normalized weights (value / total) for the candidates under the given rule."""
        count = len(candidates)
        if count == 0:
            return []
        if weight_rule == "equal":
            raw = [1.0] * count
        elif weight_rule == "score":
            raw = [1.0 / max(emp["score"], 1) for emp in candidates]
        elif weight_rule == "tenure":
            raw = [float(max(emp["tenure"], 0)) for emp in candidates]
            if sum(raw) <= 0:
                raw = [1.0] * count
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        total = sum(raw)
        return [value / total for value in raw]

    def _notify(self, message):
        listener = self.progress_listener
        if callable(listener):
            listener(message)

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        for emp in employees:
            missing = [key for key in REQUIRED_EMPLOYEE_KEYS if key not in emp]
            if missing:
                raise ValueError(f"Employee record is missing keys: {', '.join(missing)}")
        if not prizes:
            raise ValueError("No prizes configured.")
        names = set()
        for prize in prizes:
            missing = [key for key in REQUIRED_PRIZE_KEYS if key not in prize]
            if missing:
                raise ValueError(f"Prize is missing keys: {', '.join(missing)}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{prize['name']}' quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{prize['name']}' has an invalid weight rule.")
