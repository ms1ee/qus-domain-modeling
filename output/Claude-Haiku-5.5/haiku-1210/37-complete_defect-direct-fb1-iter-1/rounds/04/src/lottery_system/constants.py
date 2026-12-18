"""Shared constants used across the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Lottery persons whose round results feed the Cheng Ru group protection rule.
FALLBACK_TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person protected by the Cheng Ru group fallback mechanism.
FALLBACK_PROTECTED_DRAWER = MA_JIAQI
