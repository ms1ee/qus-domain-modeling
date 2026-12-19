"""Global constants for the lottery rule engine."""

# Department group that receives the fallback (Cheng Ru group protection).
CHENG_RU_GROUP = "Cheng Ru Group"

# Special lottery person: only previous winners are filtered, avoidance groups are ignored.
LI_BIN = "Li Bin"

# Lottery person whose prize pool is forcibly limited to the Cheng Ru group under fallback.
FALLBACK_DRAWER = "Ma Jiaqi"

# Lottery persons whose draw results are monitored for the fallback condition.
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
