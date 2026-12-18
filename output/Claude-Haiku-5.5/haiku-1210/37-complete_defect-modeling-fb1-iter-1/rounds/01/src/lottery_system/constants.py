"""Shared constants for the lottery rule engine and default configuration."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Lottery persons whose results feed the Cheng Ru group protection window.
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Lottery person whose prize pool is forcibly limited by the fallback rule.
FALLBACK_TARGET_DRAWER = MA_JIAQI

# Number of consecutive trigger-person results inspected by the fallback rule.
FALLBACK_WINDOW_SIZE = 2
