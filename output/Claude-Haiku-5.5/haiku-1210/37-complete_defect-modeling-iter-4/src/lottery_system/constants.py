"""Shared constants for lottery rules and default data names."""

# Lottery persons referenced by the PRD rules.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Department group protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru group"

# Lottery persons whose results are tracked by the fallback mechanism.
FALLBACK_TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Lottery person whose prize pool is forced to the protected group under fallback.
FALLBACK_TARGET_DRAWER = MA_JIAQI
