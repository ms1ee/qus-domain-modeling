"""Shared constants and text helpers for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"


def normalize(text: str) -> str:
    """Return a case-insensitive, whitespace-trimmed key for comparisons."""
    return text.strip().casefold()


def same_text(a: str | None, b: str | None) -> bool:
    """Compare two strings using normalized (case-insensitive) equality."""
    if a is None or b is None:
        return False
    return normalize(a) == normalize(b)
