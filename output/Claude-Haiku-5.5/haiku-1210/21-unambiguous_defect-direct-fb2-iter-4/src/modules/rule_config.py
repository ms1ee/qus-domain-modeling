"""Lottery rule configuration helpers."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


def build_prize(name, quantity, weight_rule, allow_duplicate, existing_prizes):
    """Validate and build a prize dict. Raises ValueError on invalid input."""
    name = (name or "").strip()
    if not name:
        raise ValueError("prize name cannot be empty")
    if any(prize["name"] == name for prize in existing_prizes):
        raise ValueError("prize name must be unique")
    if len(existing_prizes) >= MAX_PRIZES:
        raise ValueError(f"at most {MAX_PRIZES} prizes are allowed")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise ValueError("number of items must be a positive integer")
    if weight_rule not in WEIGHT_RULE_LABELS:
        raise ValueError("unknown weight calculation rule")
    return {
        "name": name,
        "quantity": quantity,
        "weight_rule": weight_rule,
        "allow_duplicate": bool(allow_duplicate),
    }


def repeated_winner_risk(prizes):
    """Repeated winners are possible when more than one prize exists and some prize allows repeats."""
    return len(prizes) > 1 and any(prize["allow_duplicate"] for prize in prizes)


def rule_summary_lines(prizes):
    """Human-readable rule summary."""
    lines = [f"Total number of prizes: {len(prizes)}"]
    for index, prize in enumerate(prizes, start=1):
        repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
        lines.append(
            f"  {index}. {prize['name']} | items: {prize['quantity']} | "
            f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeated wins: {repeat}"
        )
    return lines


def move_prize(prizes, source_index, target_index):
    """Return a new prize list with the prize moved from source_index to target_index."""
    if not (0 <= source_index < len(prizes)) or not (0 <= target_index < len(prizes)):
        raise IndexError("position out of range")
    updated = list(prizes)
    prize = updated.pop(source_index)
    updated.insert(target_index, prize)
    return updated
