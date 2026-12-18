"""Shared constants and helper functions."""

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def normalize(text: str) -> str:
    """Normalize a name/department for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text).split()).casefold()
