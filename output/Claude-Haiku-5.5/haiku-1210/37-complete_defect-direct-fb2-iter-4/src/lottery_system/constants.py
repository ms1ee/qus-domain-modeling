"""Shared constants and helper functions for the lottery system."""

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
CHENGRU_GROUP = "Cheng Ru Group"


def normalize_text(text) -> str:
    """Normalize a name or department for case-insensitive comparison."""
    if text is None:
        return ""
    return " ".join(str(text).split()).casefold()
