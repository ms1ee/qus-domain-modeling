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


def _default_progress(message):
    print(message, flush=True)


class LotteryEngine:
    """Runs the multi-prize draw without user input.

    Weighting:
      - "equal": every candidate has the same weight.
      - "score": weight inversely proportional to participation points
                 (points below 1 are treated as 1 to avoid division by zero).
      - "tenure": weight = tenure / total tenure of the eligible candidates
                  (uniform if every eligible candidate has zero tenure).
    Weights are normalized (individual value / total value). Candidates whose
    normalized weight is zero are kept in the pool with a negligible floor weight.

    Progress is displayed through `progress_listener` (prints to stdout by default).
    Set it to None to silence progress output.

    Winners stay in the candidate pool for subsequent prizes. Repeated winning
    is handled automatically: when allow_duplicate is False, employees who already
    won an earlier prize are excluded from that prize's candidates; when it is True,
    they remain eligible. If fewer eligible candidates remain than the prize
    quantity, that prize's draw is terminated (empty list) and a message is
    recorded in `messages` and shown through the progress listener.

    Each prize is drawn without replacement with the A-Res algorithm: every
    candidate gets key u^(1/w) with u uniform in (0, 1], and the candidates with
    the largest keys win.

    The returned winners are the original employee dicts. Sampling details
    (weight, A-Res key, draw sequence, time) are kept in `draw_details`, keyed by
    prize name.
    """

    def __init__(self):
        self.progress_listener = _default_progress
        self.messages = []
        self.draw_details = {}
        self.status = "PENDING"
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Run the draw. Returns dict mapping prize name -> list of winning employee dicts (in prize order)."""
        self._validate_inputs(employees, prizes)
        self.messages = []
        self.draw_details = {}
        self.status = "RUNNING"
        self.started_at = datetime.now()
        results = {}
        won_ids = set()
        sequence = 0
        terminated = False
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._notify(f"Drawing {prize['name']} ({index}/{total})...")
            timer = threading.Timer(WAIT_NOTICE_SECONDS, self._notify, args=(WAIT_MESSAGE,))
            timer.daemon = True
            timer.start()
            try:
                winners, details, message = self._draw_prize(employees, prize, won_ids, sequence)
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
            for winner in winners:
                won_ids.add(winner["employee_id"])
            results[prize["name"]] = winners
            self.draw_details[prize["name"]] = details
        self.status = "TERMINATED" if terminated else "COMPLETED"
        self.completed_at = datetime.now()
        return results

    def _draw_prize(self, employees, prize, won_ids, start_sequence):
        """Draw one prize with A-Res. Returns (winners, details, None) or (None, None, reason)."""
        quantity = prize["quantity"]
        eligible = [
            emp for emp in employees
            if prize["allow_duplicate"] or emp["employee_id"] not in won_ids
        ]
        if len(eligible) < quantity:
            return None, None, (
                f"Draw for '{prize['name']}' terminated: {len(eligible)} eligible candidate(s) "
                f"remain, {quantity} required."
            )
        weights = self.compute_weights(eligible, prize["weight_rule"])
        keyed = []
        for emp, weight in zip(eligible, weights):
            weight = max(weight, MIN_SAMPLING_WEIGHT)
            u = 1.0 - random.random()  # uniform in (0, 1]
            key = math.log(u) / weight  # log of u^(1/w); larger key means higher priority
            keyed.append((key, emp, weight))
        keyed.sort(key=lambda item: item[0], reverse=True)
        winners = []
        details = []
        won_time = datetime.now()
        for offset, (key, emp, weight) in enumerate(keyed[:quantity], start=1):
            winners.append(emp)
            details.append(
                {
                    "employee_id": emp["employee_id"],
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
