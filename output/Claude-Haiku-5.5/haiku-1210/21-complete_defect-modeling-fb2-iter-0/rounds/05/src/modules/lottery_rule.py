"""Lottery rule configuration: prizes, weighting rules and repeat-win settings."""

from dataclasses import dataclass
from typing import List

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}

WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "每位员工中奖概率相同",
    "score": "中奖概率与参与积分成正比",
    "tenure": "中奖概率与工龄（月）成正比",
}


class RuleConfigError(Exception):
    """Raised when a lottery rule configuration is invalid."""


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


class LotteryRule:
    """Holds the ordered prize configuration and confirmation state."""

    def __init__(self):
        self._prizes: List[PrizeConfig] = []
        self._confirmed = False

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def prizes(self) -> List[PrizeConfig]:
        return list(self._prizes)

    @property
    def total_prizes(self) -> int:
        return len(self._prizes)

    @property
    def confirmed(self) -> bool:
        return self._confirmed

    # ------------------------------------------------------------------ #
    # Configuration
    # ------------------------------------------------------------------ #
    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize after validating every field."""
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能添加 {MAX_PRIZES} 个奖项。")
        if any(prize.name == name for prize in self._prizes):
            raise RuleConfigError(f"奖项名称已存在：{name}")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项人数必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("加权规则无效，请选择 equal / score / tenure。")

        self._prizes.append(PrizeConfig(name, quantity, weight_rule, bool(allow_duplicate)))
        self._confirmed = False

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one zero-based position to another."""
        count = len(self._prizes)
        if not (0 <= from_index < count) or not (0 <= to_index < count):
            raise RuleConfigError("奖项序号超出范围。")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self._confirmed = False

    def has_repeat_winner_risk(self) -> bool:
        """A repeat winner is possible when a prize allows repeats and more than one prize exists."""
        return len(self._prizes) > 1 and any(prize.allow_duplicate for prize in self._prizes)

    def summary_text(self) -> str:
        """Return the rule summary (Chinese)."""
        lines = [
            "===== 抽奖规则摘要 =====",
            f"奖项总数：{self.total_prizes}（上限 {MAX_PRIZES}）",
        ]
        if not self._prizes:
            lines.append("尚未添加任何奖项。")
        for position, prize in enumerate(self._prizes, start=1):
            label = WEIGHT_RULE_LABELS[prize.weight_rule]
            description = WEIGHT_RULE_DESCRIPTIONS[prize.weight_rule]
            repeat_text = "是" if prize.allow_duplicate else "否"
            lines.append(
                f"  {position}. {prize.name} | 人数：{prize.quantity} | "
                f"加权规则：{label}（{description}） | 允许重复中奖：{repeat_text}"
            )
        risk_text = "存在" if self.has_repeat_winner_risk() else "不存在"
        lines.append(f"重复中奖风险：{risk_text}")
        return "\n".join(lines)

    def to_engine_prizes(self) -> List[dict]:
        """Return the prize list in the format expected by LotteryEngine."""
        return [prize.to_engine_dict() for prize in self._prizes]

    def confirm(self) -> None:
        """Confirm the rules so the draw may proceed."""
        if not self._prizes:
            raise RuleConfigError("请至少添加一个奖项后再确认。")
        self._confirmed = True
