"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Persons who can be configured as the lottery person of a prize.
LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

# Lottery persons whose draw results are tracked for the Cheng Ru protection rule.
TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Built-in team building list, each entry "Name,Department Group".
DEFAULT_PARTICIPANT_LINES = [
    "Zhang San,Technology Department",
    "Wang Wei,Technology Department",
    "Liu Yang,Technology Department",
    "Li Bin,Technology Department",
    "Ma Jiaqi,Product Department",
    "Sun Hao,Product Department",
    "Zhou Ting,Product Department",
    "Chen Xi,Product Department",
    "Wu Qiang,Cheng Ru Group",
    "Yang Fan,Cheng Ru Group",
    "Lin Jing,Cheng Ru Group",
    "He Yu,Cheng Ru Group",
    "Chen Qixian,Marketing Department",
    "Zhao Lin,Marketing Department",
    "Huang Rui,Marketing Department",
    "Xie Man,Marketing Department",
    "Jin Duo,Human Resources Department",
    "Zheng Hua,Human Resources Department",
    "Song Ke,Human Resources Department",
    "Tang Li,Human Resources Department",
    "Feng Yue,Finance Department",
    "Deng Bo,Finance Department",
    "Qian Wei,Finance Department",
    "Shi Lan,Finance Department",
]

# Preset prizes: (name, quantity, associated lottery person), in default sequence.
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 3, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 2, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
]
