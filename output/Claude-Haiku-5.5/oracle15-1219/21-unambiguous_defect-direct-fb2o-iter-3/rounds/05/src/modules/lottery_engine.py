import math
import random
import threading


class LotteryEngine:
    """Runs weighted random sampling draws using the A-Res algorithm."""

    LONG_DRAW_THRESHOLD = 3.0

    def __init__(self, random_source=None):
        self._rng = random_source if random_source is not None else random.SystemRandom()

    def execute_lottery(self, employees, prizes):
        """
        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict {prize name: list of winning employees}.
        """
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...")

            weighted = []
            for emp in pool:
                weight = self.compute_weight(emp, prize["weight_rule"])
                if weight > 0:
                    weighted.append((emp, weight))

            if quantity <= 0 or len(weighted) < quantity:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(required {quantity}, available {len(weighted)}). "
                    f"The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._draw_with_notice(weighted, quantity)
            results[name] = winners
            for winner in winners:
                print(f"  Winner: {winner['name']} ({winner['employee_id']})")

            if not prize.get("allow_duplicate", False):
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        return results

    @staticmethod
    def compute_weight(employee, weight_rule):
        """
        Raw weights are used by A-Res; normalized probabilities w_i / sum(w) are implied.
        equal -> 1 for everyone; score -> participation points; tenure -> months of employment.
        """
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(max(employee["score"], 0))
        if weight_rule == "tenure":
            return float(max(employee["tenure"], 0))
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _draw_with_notice(self, weighted, k):
        timer = threading.Timer(self.LONG_DRAW_THRESHOLD, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(weighted, k)
        finally:
            timer.cancel()

    def _a_res(self, weighted, k):
        """
        Algorithm A-Res (Efraimidis & Spirakis): key_i = u_i ** (1 / w_i), keep top k keys.
        Computed in log space as ln(u_i) / w_i to avoid numerical underflow.
        """
        keyed = []
        for position, (emp, weight) in enumerate(weighted):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, position, emp))
        keyed.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        return [emp for _, _, emp in keyed[:k]]
