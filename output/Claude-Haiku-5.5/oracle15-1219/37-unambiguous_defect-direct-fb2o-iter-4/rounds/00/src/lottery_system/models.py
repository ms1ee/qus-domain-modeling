"""Core data models and shared helpers."""

from dataclasses import dataclass, field

# Well-known lottery persons and groups referenced by special rules.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
CHENG_RU_GROUP = "Cheng Ru Group"


def normalize(text: str | None) -> str:
    """Normalize a name or group for case-insensitive comparison."""
    if not text:
        return ""
    return " ".join(text.split()).lower()


@dataclass(frozen=True)
class User:
    """A participant with a name and department group."""

    name: str
    department: str


@dataclass
class Prize:
    """A prize configuration."""

    name: str
    quantity: int
    avoid_groups: list[str] = field(default_factory=list)
    associated_drawer: str | None = None


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return "cheng ru" in normalize(user.department)
