"""Constants and built-in data for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# Built-in team building list: (name, department group)
DEFAULT_USERS = [
    ("Zhang San", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Chen Hao", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Lei", "Product Department"),
    ("Zhou Jing", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Chen Qixian", "Cheng Ru Group"),
    ("Jin Duo", "Cheng Ru Group"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Xu Ning", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Gao Yue", "Marketing Department"),
    ("Lin Xia", "Marketing Department"),
    ("He Peng", "Marketing Department"),
    ("Huang Wei", "Finance Department"),
    ("Zheng Ying", "Finance Department"),
    ("Luo Jun", "Finance Department"),
    ("Song Mei", "HR Department"),
    ("Tang Hao", "HR Department"),
    ("Han Bing", "HR Department"),
    ("Feng Lan", "Operations Department"),
    ("Cao Yu", "Operations Department"),
    ("Deng Hui", "Operations Department"),
    ("Xie Long", "Operations Department"),
]

# Preset prizes: (name, quantity, avoid_groups, associated_drawer)
PRESET_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]
