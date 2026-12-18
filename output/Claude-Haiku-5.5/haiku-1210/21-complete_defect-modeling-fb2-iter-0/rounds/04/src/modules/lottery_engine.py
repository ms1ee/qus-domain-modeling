"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime

ORDINAL_NAMES = ["First", "Second", "Third", "Fourth", "Fifth"]
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Algorithm A-Res (Efraimidis & Spirakis): each candidate i with weight w_i
    receives key k_i = u_i ** (1 / w_i), where u_i is uniform in (0, 1].
    The top-k keys give a weighted sample without replacement. Candidates are
    ordered by ln(k_i) = ln(u_i) / w_i, which gives the same order and is
    numerically stable; the reported selection key is k_i itself.
    """

    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self, random_source=None):
        # Default to the global random module so random.seed() controls reproducibility.
        self._random = random_source if random_source is not None else random
        self.algorithm = "A-Res"
        self.started_at = None
        self.completed_at = None
        self.messages = []
        self.winner_details = {}

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts
        (ordered from the highest selection key to the lowest).
        """
        self._validate_prizes(prizes)

        self.started_at = datetime.now()
        self.completed_at = None
        self.messages = []
        self.winner_details = {}

        results = {}
        all_winners = set()          # indices of everyone who has already won
        non_repeat_winners = set()   # indices of winners of prizes that disallow repeats
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            weight_rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {self._ordinal_label(position - 1)} ({position}/{total_prizes})...")

            timer = self._start_wait_timer()
            try:
                excluded = non_repeat_winners if allow_duplicate else all_winners

                eligible = []
                for index, employee in enumerate(employees):
                    if index in excluded:
                        continue
                    weight = self._weight_of(employee, weight_rule)
                    if weight > 0:
                        eligible.append((index, weight))

                if len(eligible) < quantity:
                    message = (
                        f"{name}: 可抽取候选人不足（需要 {quantity} 人，仅剩 {len(eligible)} 人），"
                        f"本奖项抽奖已终止。"
                    )
                    self.messages.append(message)
                    print(message)
                    results[name] = []
                    self.winner_details[name] = []
                    continue

                selected = self._a_res_select(eligible, quantity)
            finally:
                timer.cancel()

            winner_indices = [index for _, index, _ in selected]
            results[name] = [employees[index] for index in winner_indices]
            self.winner_details[name] = [
                {
                    "index": index,
                    "selection_key": math.exp(log_key),  # k = u ** (1 / w), in (0, 1]
                    "weight": weight,
                }
                for log_key, index, weight in selected
            ]

            all_winners.update(winner_indices)
            if not allow_duplicate:
                non_repeat_winners.update(winner_indices)

        self.completed_at = datetime.now()
        print("Lottery draw completed.")
        return results

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _a_res_select(self, eligible, quantity):
        """Select `quantity` candidates from (index, weight) pairs using A-Res.

        u is drawn from (0, 1] as 1 - random(), where random() is in [0, 1).
        Returns a list of (log_key, index, weight), highest key first.
        """
        keyed = []
        for index, weight in eligible:
            u = 1.0 - self._random.random()  # uniform in (0, 1]
            log_key = math.log(u) / weight
            keyed.append((log_key, index, weight))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return keyed[:quantity]

    @staticmethod
    def _weight_of(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    @staticmethod
    def _ordinal_label(zero_based_position):
        if zero_based_position < len(ORDINAL_NAMES):
            return f"{ORDINAL_NAMES[zero_based_position]} Prize"
        return f"Prize {zero_based_position + 1}"

    def _start_wait_timer(self):
        """Show a waiting message if a single draw takes longer than the threshold."""
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        return timer

    @staticmethod
    def _validate_prizes(prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name must not be empty.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}: {prize.get('weight_rule')}")
