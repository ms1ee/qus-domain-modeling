"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

KNOWN_DRAWERS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

# Built-in team building list: (name, department group)
DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Product Department"),
    ("Wang Wu", "Cheng Ru Group"),
    ("Zhao Liu", "Marketing Department"),
    ("Chen Qixian", "Human Resources Department"),
    ("Jin Duo", "Cheng Ru Group"),
    ("Ma Jiaqi", "Finance Department"),
    ("Li Bin", "Technology Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Cheng Ru Group"),
    ("Wu Jiu", "Marketing Department"),
    ("Zheng Shi", "Operations Department"),
    ("Qian Yi", "Technology Department"),
    ("Feng Ming", "Product Department"),
]

# Built-in preset prizes: (name, quantity), in default addition order
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 6),
    ("Second Prize - Shopping Cards", 4),
    ("First Prize - 1 Day Annual Leave", 2),
]
