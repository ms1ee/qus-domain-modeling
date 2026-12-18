"""Shared constants: built-in lists, preset prizes and special rule names."""

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Lottery persons whose draw results feed the Cheng Ru group protection check.
PROTECTED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

# Built-in team building list, same format as custom uploads: "Name,Department Group"
DEFAULT_USER_LINES = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Chen Qixian,Technology Department",
    "Zhao Liu,Product Department",
    "Jin Duo,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Li Bin,Operations Department",
    "Wu Jiu,Operations Department",
    "Zheng Shi,Operations Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Liu Yi,Cheng Ru Group",
    "Chen Er,Cheng Ru Group",
    "Yang San,Cheng Ru Group",
    "Huang Si,Marketing Department",
    "Zhu Wu,Marketing Department",
    "Xu Liu,Marketing Department",
    "Hu Qi,Finance Department",
    "He Ba,Finance Department",
    "Gao Jiu,Human Resources Department",
    "Lin Shi,Human Resources Department",
]

# Preset prizes: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 10, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 5, ["Product Department"], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 2, [], MA_JIAQI),
]
