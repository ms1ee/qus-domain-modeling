"""Shared constants and small helper functions for the lottery system."""

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"

# Names that may be selected as the associated lottery person of a prize.
LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

_CHENG_RU_ALIASES = {"cheng ru group", "chengru group", "cheng ru"}


def normalize(text) -> str:
    """Normalize a name or department for case/whitespace-insensitive comparison."""
    return " ".join(str(text).split()).casefold()


def same_person(a, b) -> bool:
    """Return True when two names refer to the same person (or group label)."""
    if a is None or b is None:
        return False
    return normalize(a) == normalize(b)


def is_cheng_ru_group(department) -> bool:
    """Return True when the department belongs to the Cheng Ru group."""
    return normalize(department) in _CHENG_RU_ALIASES
