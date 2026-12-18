"""Lottery execution engine using weighted random sampling (A-Res)."""

import random
import threading


class LotteryEngine:
    """Runs multi-prize lottery draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def execute_lottery(self, employees, prizes):
        """Run the draw for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        The candidate pool always contains every employee: winners always remain
        in the pool for subsequent prizes. If a prize does not allow repeated wins,
        employees who already won an earlier prize get zero weight for it (they stay
        in the pool but are not eligible). If fewer eligible candidates than the
        prize quantity remain, that prize's draw is terminated and it receives an
        empty list.

        Returns dict: prize name -> list of winning employee dicts.
        """
        results = {}
        total_prizes = len(prizes)
        won_ids = set()

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            print(f"Drawing {name} ({index}/{total_prizes})...")

            if rule not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            weights = self._compute_weights(employees, rule, won_ids, allow_duplicate)
            eligible_count = sum(1 for w in weights if w > 0)

            if quantity <= 0 or eligible_count < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {eligible_count}. Draw terminated for this prize."
                )
                results[name] = []
                continue

            timer = threading.Timer(
                self.WAIT_THRESHOLD_SECONDS,
                lambda: print("Drawing, please wait..."),
            )
            timer.daemon = True
            timer.start()
            try:
                winners = self._weighted_sample(employees, weights, quantity)
            finally:
                timer.cancel()

            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        return results

    def _compute_weights(self, candidates, rule, won_ids, allow_duplicate):
        """Compute normalized weights: individual metric value / total metric value.

        Ineligible candidates (previous winners when repeats are not allowed) get
        a metric of zero, so their normalized weight is zero.
        """
        n = len(candidates)
        if rule == "equal":
            # Every eligible employee has an equal chance
            metrics = [1.0] * n
        elif rule == "score":
            # Inversely proportional to participation points (smoothed so 0 points is finite)
            metrics = [1.0 / (float(e["score"]) + 1.0) for e in candidates]
        elif rule == "tenure":
            # Proportional to length of employment
            metrics = [max(float(e["tenure"]), 0.0) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        if not allow_duplicate:
            metrics = [
                0.0 if e["employee_id"] in won_ids else m
                for e, m in zip(candidates, metrics)
            ]

        total = sum(metrics)
        if total <= 0:
            return [0.0] * n
        return [m / total for m in metrics]

    def _weighted_sample(self, candidates, weights, k):
        """A-Res weighted random sampling without replacement (Efraimidis-Spirakis).

        Each candidate i gets key_i = r_i ** (1 / w_i), with r_i uniform in [0, 1).
        The k candidates with the largest keys are selected.
        Zero-weight candidates get key 0 and are never preferred over positive weights.
        """
        keyed = []
        for index, (employee, weight) in enumerate(zip(candidates, weights)):
            r = random.random()
            if weight > 0:
                key = r ** (1.0 / weight)
            else:
                key = 0.0
            keyed.append((key, index, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(item[2]) for item in keyed[:k]]
