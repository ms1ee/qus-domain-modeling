"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Lottery persons whose results are tracked for the Cheng Ru group fallback.
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is protected by the fallback mechanism.
FALLBACK_TARGET_DRAWER = MA_JIAQI

# Number of consecutive trigger-person results that must be tracked.
FALLBACK_WINDOW = 2
