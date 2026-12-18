"""Shared constants for the lottery system."""

# Department group protected by the fallback rule (Cheng Ru group protection).
PROTECTED_GROUP = "Cheng Ru Group"

# Special lottery persons.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Prize level used for custom prizes (lower number = higher prize).
CUSTOM_PRIZE_LEVEL = 4

# Preset prizes: (name, quantity, level). Level 1 is the highest prize.
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, 3),
    ("Second Prize - Shopping Cards", 3, 2),
    ("First Prize - 1 Day Annual Leave", 1, 1),
]
