"""Shared constants: drawer names, special groups, and built-in default data."""

CHENG_RU_GROUP = "Cheng Ru group"

DRAWER_CHEN_QIXIAN = "Chen Qixian"
DRAWER_JIN_DUO = "Jin Duo"
DRAWER_MA_JIAQI = "Ma Jiaqi"
DRAWER_LI_BIN = "Li Bin"

KNOWN_DRAWERS = (
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_MA_JIAQI,
    DRAWER_LI_BIN,
)

# Built-in team building participant list: (name, department group)
DEFAULT_USERS = [
    ("Chen Qixian", "Cheng Ru group"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Li Bin", "Technology Department"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Product Department"),
    ("Wang Wu", "Marketing Department"),
    ("Zhao Liu", "Cheng Ru group"),
    ("Sun Qi", "Human Resources Department"),
    ("Zhou Ba", "Finance Department"),
    ("Wu Jiu", "Marketing Department"),
    ("Zheng Shi", "Cheng Ru group"),
    ("Feng Yi", "Technology Department"),
    ("Chu Er", "Product Department"),
    ("Wei San", "Finance Department"),
    ("Jiang Si", "Human Resources Department"),
    ("Shen Wu", "Cheng Ru group"),
    ("Han Liu", "Marketing Department"),
    ("Yang Qi", "Technology Department"),
    ("Zhu Ba", "Product Department"),
]

# Preset prizes: (name, quantity, associated lottery person or None)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, DRAWER_CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, DRAWER_JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, DRAWER_MA_JIAQI),
]
