"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Number of consecutive Chen Qixian / Jin Duo draw results that must all
# lack a Cheng Ru Group member to trigger the fallback protection.
FALLBACK_TRIGGER_COUNT = 2

DRAWER_OPTIONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]
