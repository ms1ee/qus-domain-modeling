"""Shared configuration constants for the lottery system."""

# Department group whose members are protected by the fallback rule.
CHENG_RU_GROUP = "Cheng Ru Group"

# Lottery persons referenced by the rule engine.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# If neither of the last two draws by these persons contains a Cheng Ru member,
# the next draw by MA_JIAQI is limited to Cheng Ru members.
PROTECTION_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Lottery persons offered in the interactive prize configuration.
DRAWER_CHOICES = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

DEFAULT_CSV_DATE_FORMAT = "%Y%m%d"
