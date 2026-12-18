"""Shared constants and small helpers for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

LOTTERY_PERSONS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

# Draws by these lottery persons are recorded for the Cheng Ru fallback check.
FALLBACK_SOURCE_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is forced to Cheng Ru Group under the fallback.
FALLBACK_TARGET_DRAWER = MA_JIAQI


def names_match(first, second) -> bool:
    """Case-insensitive, whitespace-tolerant comparison of two names or labels."""
    if not first or not second:
        return False
    return first.strip().lower() == second.strip().lower()
