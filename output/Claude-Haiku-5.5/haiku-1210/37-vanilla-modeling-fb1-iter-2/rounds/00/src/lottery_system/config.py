"""Static configuration and built-in default data."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Lottery persons that can be associated with a prize.
LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

# Built-in team building participant list ("Name,Department Group" per line).
DEFAULT_LIST_LINES = [
    "Chen Qixian,Cheng Ru Group",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Technology Department",
    "Li Bin,Marketing Department",
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Cheng Ru Group",
    "Zhao Liu,Finance Department",
    "Sun Qi,Cheng Ru Group",
    "Zhou Ba,Human Resources Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Technology Department",
    "Feng Yi,Product Department",
    "Chen Er,Cheng Ru Group",
    "Chu San,Finance Department",
    "Wei Si,Human Resources Department",
    "Jiang Wu,Operations Department",
    "Shen Liu,Operations Department",
    "Han Qi,Cheng Ru Group",
    "Yang Ba,Marketing Department",
]

# Preset prize library: (name, quantity, associated lottery person)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
]
