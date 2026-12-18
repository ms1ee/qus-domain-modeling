"""Shared constants for the lottery system."""

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

# Fallback (Cheng Ru group protection) configuration.
CHENG_RU_GROUP = "Cheng Ru Group"
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_TARGET_DRAWER = MA_JIAQI
