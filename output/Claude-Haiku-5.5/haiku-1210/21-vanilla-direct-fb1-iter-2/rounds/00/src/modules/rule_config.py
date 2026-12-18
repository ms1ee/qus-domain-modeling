"""Lottery rule configuration: prizes, ordering and summary."""

from __future__ import annotations

import copy
from typing import Dict, List

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (equal chance)",
    "score": "Points-based weighting (proportional to participation points)",
    "tenure": "Tenure-based weighting (proportional to length of employment)",
}


class RuleConfig:
    """Holds the ordered list of prizes for a lottery."""

    MAX_PRIZES = 5

    def __init__(self) -> None:
        self.prizes: List[Dict] = []

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize. Raises ValueError (Chinese message) on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称已存在：{name}")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项。")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def move_prize(self, source_index: int, target_index: int) -> None:
        """Move a prize from one zero-based position to another."""
        if not (0 <= source_index < len(self.prizes)) or not (0 <= target_index < len(self.prizes)):
            raise IndexError("奖项序号超出范围。")
        prize = self.prizes.pop(source_index)
        self.prizes.insert(target_index, prize)

    def get_prizes(self) -> List[Dict]:
        """Return a deep copy of the prize list in draw order."""
        return copy.deepcopy(self.prizes)

    def total_quantity(self) -> int:
        return sum(p["quantity"] for p in self.prizes)

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when multiple prizes exist and any allows duplicates."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def summary(self, employee_count: int) -> str:
        """Return the rule summary shown before the draw."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self.prizes, 1):
            lines.append(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append(f"Total items to draw: {self.total_quantity()}")
        if self.total_quantity() > employee_count:
            lines.append("WARNING: total items exceed the number of employees.")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible across prizes "
                "(some prizes allow repeat wins)."
            )
        return "\n".join(lines)
