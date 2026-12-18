"""Lottery rule configuration: prizes, weighting rules and summary."""

from typing import Dict, List


class RuleConfig:
    """Holds the configured prizes for a lottery."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting (every employee has an equal chance)",
        "score": "Points-based weighting (probability inversely proportional to points)",
        "tenure": "Tenure-based weighting (probability proportional to length of employment)",
    }

    def __init__(self) -> None:
        self.prizes: List[Dict] = []

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize. Raises ValueError on invalid configuration."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index: int) -> None:
        """Remove the prize at the given zero-based index."""
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize index.")
        del self.prizes[index]

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize to a new position in the draw order."""
        if not (0 <= from_index < len(self.prizes) and 0 <= to_index < len(self.prizes)):
            raise ValueError("Invalid prize index.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def has_duplicate_risk(self) -> bool:
        """Repeated winners are possible when a prize allows duplicates and several prizes exist."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def is_ready(self) -> bool:
        return len(self.prizes) > 0

    def to_engine_prizes(self) -> List[Dict]:
        """Copies of the prize configurations in draw order."""
        return [dict(p) for p in self.prizes]

    def summary(self) -> str:
        """Rule summary shown before the draw starts."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {self.WEIGHT_RULES[prize['weight_rule']]} | "
                f"Repeated wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_duplicate_risk():
            lines.append("WARNING: Risk of repeated winners - some prizes allow an employee to win more than once.")
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)
