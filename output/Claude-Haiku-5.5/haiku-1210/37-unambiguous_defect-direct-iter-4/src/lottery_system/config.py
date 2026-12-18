"""Constants and built-in default data for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Built-in default team building list: (name, department)
DEFAULT_USERS = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Li Bin", "Operations Department"),
    ("Zhang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Zhao Min", "Technology Department"),
    ("Sun Lei", "Product Department"),
    ("Zhou Jing", "Product Department"),
    ("Wu Hao", "Product Department"),
    ("Xu Ning", "Product Department"),
    ("Hu Tao", "Marketing Department"),
    ("Guo Yan", "Marketing Department"),
    ("He Qiang", "Marketing Department"),
    ("Lin Xia", "Marketing Department"),
    ("Gao Peng", "Cheng Ru Group"),
    ("Luo Mei", "Cheng Ru Group"),
    ("Song Jie", "Cheng Ru Group"),
    ("Tang Ying", "Human Resources Department"),
    ("Han Bo", "Human Resources Department"),
    ("Feng Lan", "Human Resources Department"),
    ("Cao Yu", "Operations Department"),
    ("Deng Hui", "Operations Department"),
]

# Built-in default prize library:
# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 2, [], MA_JIAQI),
]
