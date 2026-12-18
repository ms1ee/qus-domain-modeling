"""Shared constants for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

RESULT_FILE_PREFIX = "awards_result_"
CSV_HEADER = ["Name", "Department", "Prize"]

# Built-in team building list: (name, department group)
DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Marketing Department"),
    ("Li Bin", "Operations Department"),
    ("Sun Qi", CHENG_RU_GROUP),
    ("Zhou Ba", CHENG_RU_GROUP),
    ("Wu Jiu", CHENG_RU_GROUP),
    ("Zheng Shi", CHENG_RU_GROUP),
    ("Feng Yi", "Finance Department"),
    ("Chu Er", "Finance Department"),
    ("Wei San", "Marketing Department"),
    ("Jiang Si", "Operations Department"),
    ("Shen Wu", "Human Resources Department"),
    ("Han Liu", "Human Resources Department"),
    ("Yang Qi", "Marketing Department"),
    ("Zhu Ba", "Operations Department"),
]

# Preset prize library: (name, quantity)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]
