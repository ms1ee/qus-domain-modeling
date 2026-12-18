"""Shared constants for the lottery system."""

# Department group protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru Group"

# Special lottery person: only previous winners are filtered, avoidance groups are ignored.
LI_BIN = "Li Bin"

# Lottery person whose prize pool may be forcibly limited to the Cheng Ru group.
MA_JIAQI = "Ma Jiaqi"

# Lottery persons whose round results are tracked for the fallback mechanism.
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")

# Suggested lottery persons shown to the operator.
KNOWN_DRAWERS = ("Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin")
