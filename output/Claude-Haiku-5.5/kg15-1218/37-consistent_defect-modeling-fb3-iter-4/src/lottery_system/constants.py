"""Built-in data and special rule names used by the lottery system."""

CHENG_RU_GROUP = "Cheng Ru group"

# Special lottery persons referenced by the rule engine.
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Commands accepted during the lottery process.
CMD_PAUSE = "pause"
CMD_CONTINUE = "continue"
CMD_TERMINATE = "terminate"
LOTTERY_COMMANDS = (CMD_PAUSE, CMD_CONTINUE, CMD_TERMINATE)

# Built-in team building participant list: (name, department group).
DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Chen Qixian", CHENG_RU_GROUP),
    ("Jin Duo", CHENG_RU_GROUP),
    ("Ma Jiaqi", "Marketing Department"),
    ("Li Bin", "Human Resources Department"),
    ("Sun Qi", CHENG_RU_GROUP),
    ("Zhou Ba", "Marketing Department"),
    ("Wu Jiu", "Finance Department"),
    ("Zheng Shi", "Finance Department"),
    ("Feng Yi", "Technology Department"),
    ("Chu Er", CHENG_RU_GROUP),
    ("Wei San", "Product Department"),
    ("Jiang Si", "Human Resources Department"),
    ("Shen Wu", "Operations Department"),
    ("Han Liu", "Operations Department"),
    ("Yang Qi", CHENG_RU_GROUP),
    ("Zhu Ba", "Technology Department"),
]

# Preset prizes: (name, quantity).
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]
