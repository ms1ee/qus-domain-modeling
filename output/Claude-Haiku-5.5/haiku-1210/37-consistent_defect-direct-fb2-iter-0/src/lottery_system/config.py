"""Shared constants and built-in default data."""

# Special lottery person names used by the rule engine.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Department group protected by the fallback mechanism.
CHENG_RU_GROUP = "Cheng Ru Group"

# Built-in team building list, format: "Name,Department Group".
DEFAULT_USER_LINES = [
    "Zhang Wei,Technology Department",
    "Wang Fang,Technology Department",
    "Liu Yang,Technology Department",
    "Chen Hao,Product Department",
    "Zhao Min,Product Department",
    "Sun Lei,Product Department",
    "Zhou Jie,Marketing Department",
    "Wu Qing,Marketing Department",
    "Zheng Ting,Marketing Department",
    "Li Bin,Human Resources Department",
    "Xu Ning,Human Resources Department",
    "Chen Qixian,Finance Department",
    "Jin Duo,Finance Department",
    "Ma Jiaqi,Operations Department",
    "Gao Yuan,Operations Department",
    "Lin Xiao,Cheng Ru Group",
    "He Peng,Cheng Ru Group",
    "Luo Mei,Cheng Ru Group",
    "Tang Yu,Cheng Ru Group",
    "Liang Jing,Cheng Ru Group",
]

# Built-in preset prizes: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 6, [], None),
    ("Second Prize - Shopping Cards", 3, ["Product Department"], CHEN_QIXIAN),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]
