"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Lottery persons whose round results feed the Cheng Ru group protection check.
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is forcibly limited when the fallback is active.
FALLBACK_TARGET_DRAWER = MA_JIAQI
