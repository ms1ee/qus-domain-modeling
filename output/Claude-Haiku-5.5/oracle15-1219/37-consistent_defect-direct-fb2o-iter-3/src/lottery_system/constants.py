"""Shared constants for lottery persons and special rules."""

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

CHENG_RU_GROUP = "Cheng Ru group"

# Fallback (Cheng Ru group protection) configuration:
# if the last two draws by these persons contained no Cheng Ru group member,
# the next draw by FALLBACK_TARGET_DRAWER is limited to Cheng Ru group members.
FALLBACK_SOURCE_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_TARGET_DRAWER = MA_JIAQI

LOTTERY_PERSONS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)
