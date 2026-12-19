"""Built-in configuration: default participant list, default prizes and special names."""

# Lottery persons with special rules
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Department group protected by the fallback mechanism
CHENG_RU_GROUP = "Cheng Ru Group"

# Built-in team building list: (name, department group)
DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Chen Qixian", CHENG_RU_GROUP),
    ("Jin Duo", CHENG_RU_GROUP),
    ("Ma Jiaqi", CHENG_RU_GROUP),
    ("Xu Ran", CHENG_RU_GROUP),
    ("Lu Tao", CHENG_RU_GROUP),
    ("Li Bin", "Marketing Department"),
    ("Wu Jing", "Marketing Department"),
    ("Zheng Hao", "Marketing Department"),
    ("Feng Lei", "Operations Department"),
    ("Chu Yan", "Operations Department"),
    ("Wei Ming", "Operations Department"),
    ("Shen Fang", "Finance Department"),
    ("Han Bo", "Finance Department"),
    ("Yang Xue", "Finance Department"),
]

# Preset prizes: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 6, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]
