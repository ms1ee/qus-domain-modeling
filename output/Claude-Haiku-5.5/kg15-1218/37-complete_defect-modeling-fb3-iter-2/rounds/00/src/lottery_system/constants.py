"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Lottery persons whose round results feed the Cheng Ru group protection check.
TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Lottery person whose prize pool is limited by the Cheng Ru group protection.
FALLBACK_DRAWER = MA_JIAQI
