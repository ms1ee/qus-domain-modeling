"""Lottery rule (prize) configuration."""

from dataclasses import dataclass

MAX_PRIZES = 5
WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


@dataclass
class PrizeConfig:
    """Configuration of a single prize."""

    name: str
    quantity: int
    weight_rule: str
    allow_duplicate: bool

    def to_engine_dict(self) -> dict:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule,
            "allow_duplicate": self.allow_duplicate,
        }


class RuleConfigurator:
    """Holds prize configuration and produces rule summaries."""

    def __init__(self):
        self._prizes: list[PrizeConfig] = []
        self.confirmed: bool = False

    @property
    def prizes(self) -> list[PrizeConfig]:
        return list(self._prizes)

    def clear(self) -> None:
        self._prizes = []
        self.confirmed = False

    def add_prize(self, name: str, quantity: int, weight_rule: str,
                  allow_duplicate: bool) -> PrizeConfig:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("奖项名称不能为空。")
        if any(p.name == clean_name for p in self._prizes):
            raise ValueError(f"奖项名称重复：{clean_name}。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        prize = PrizeConfig(clean_name, quantity, weight_rule, allow_duplicate)
        self._prizes.append(prize)
        return prize

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one zero-based position to another."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise ValueError("奖项序号超出范围。")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def total_prizes(self) -> int:
        return len(self._prizes)

    def total_items(self) -> int:
        return sum(p.quantity for p in self._prizes)

    def has_repeat_winner_risk(self) -> bool:
        """Repeated winners are possible when a prize allows repeats and there are several prizes."""
        return len(self._prizes) >= 2 and any(p.allow_duplicate for p in self._prizes)

    def confirm(self) -> None:
        self.confirmed = True

    def summary_text(self) -> str:
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize.name} | items: {prize.quantity} | "
                f"weighting: {WEIGHT_RULES[prize.weight_rule]} | "
                f"repeat wins allowed: {'yes' if prize.allow_duplicate else 'no'}"
            )
        lines.append(f"Total number of prizes: {self.total_prizes()}")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: There is a risk of repeated winners. "
                "Some employees may win more than one prize."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)

    def to_engine_prizes(self) -> list[dict]:
        return [prize.to_engine_dict() for prize in self._prizes]
