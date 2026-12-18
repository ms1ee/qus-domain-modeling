"""Business constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Fallback (Cheng Ru group protection): draws by these persons are monitored.
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# The person whose prize pool is forcibly limited when the fallback is active.
FALLBACK_DRAWER = MA_JIAQI

# Preset prizes: (name, quantity, associated lottery person)
DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 3, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 2, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
)
