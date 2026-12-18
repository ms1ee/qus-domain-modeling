import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")


class LotteryEngine:
    """Weighted random sampling draw engine based on the A-Res algorithm.

    A-Res: for each candidate with weight w, draw u ~ Uniform(0, 1] and compute
    key = u ** (1 / w). The k candidates with the largest keys are selected.
    Computed in log space as ln(u) / w for numerical stability; this ordering
    is identical to ordering by u ** (1 / w). Individual normalized weights
    (metric / total metric) give the same ordering, so raw metric values are used.
    """

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        self._validate(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_prize(pool, prize)
            results[name] = winners

            if winners and not prize["allow_duplicate"]:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate(prizes):
        names = set()
        for prize in prizes:
            for key in REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"奖项配置缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 {prize['name']} 的数量必须为正整数")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"奖项 {prize['name']} 的权重规则无效: {prize['weight_rule']}")

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(0.0, float(employee["score"]))
        return max(0.0, float(employee["tenure"]))

    def _draw_prize(self, pool, prize):
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        candidates = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            print(
                f"Not enough candidates for {prize['name']}: need {quantity}, "
                f"available {len(candidates)}. Draw terminated for this prize."
            )
            return []

        timer = threading.Timer(
            WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res(candidates, quantity)
        finally:
            timer.cancel()
        return selected

    def _a_res(self, candidates, k):
        keyed = []
        for index, (employee, weight) in enumerate(candidates):
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight  # equivalent to ordering by u ** (1 / w)
            keyed.append((key, index, employee))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [employee for _, _, employee in keyed[:k]]
