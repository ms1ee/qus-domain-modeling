"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru group"

LI_BIN = "Li Bin"

FALLBACK_TRIGGER_PERSONS = ("Chen Qixian", "Jin Duo")

FALLBACK_TARGET_PERSON = "Ma Jiaqi"

LOTTERY_PERSONS = ("Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin")


def normalize_group(name) -> str:
    """Normalize a department/group name for case-insensitive comparison."""
    return " ".join(str(name or "").split()).casefold()
