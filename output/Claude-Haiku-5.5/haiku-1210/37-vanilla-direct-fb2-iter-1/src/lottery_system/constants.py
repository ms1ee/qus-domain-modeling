"""Shared constants and built-in default data."""

# Special department group protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru Group"

# Special lottery persons referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Built-in team building participant list: (name, department group).
DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", CHENG_RU_GROUP),
    ("Zheng Shi", CHENG_RU_GROUP),
    ("Feng Yi", CHENG_RU_GROUP),
    ("Chen Qixian", "Marketing Department"),
    ("Chu Er", "Marketing Department"),
    ("Wei San", "Marketing Department"),
    ("Jin Duo", "Finance Department"),
    ("Shen Si", "Finance Department"),
    ("Han Wu", "Finance Department"),
    ("Ma Jiaqi", "Human Resources Department"),
    ("Yang Liu", "Human Resources Department"),
    ("Zhu Qi", "Human Resources Department"),
    ("Li Bin", "Operations Department"),
    ("Xu Ba", "Operations Department"),
    ("Kong Jiu", "Operations Department"),
]

# Preset prizes: (name, quantity), in default addition order.
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]
