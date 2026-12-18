"""Core data models and shared constants for the lottery system."""

from dataclasses import dataclass, field

# Department group that receives the "Cheng Ru group" protection rule.
CHENG_RU_GROUP = "Cheng Ru group"

# Drawer with the special rule: only previous winners are filtered out.
LI_BIN = "Li Bin"

# Drawer whose prize pool may be forced to the Cheng Ru group.
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"

# Drawers whose draw results are monitored by the fallback mechanism.
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")


@dataclass(frozen=True)
class User:
    """A participant in the team building event."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configured for a lottery round."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None
