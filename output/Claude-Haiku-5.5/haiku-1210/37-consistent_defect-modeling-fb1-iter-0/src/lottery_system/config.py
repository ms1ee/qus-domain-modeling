"""Static configuration and built-in data for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

LOTTERY_PERSONS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

# Built-in team building participant list: (name, department group)
DEFAULT_PARTICIPANTS = (
    ("Zhang San", "Technology Department"),
    ("Chen Qixian", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Zhou Jie", "Product Department"),
    ("Li Na", "Cheng Ru Group"),
    ("Wu Tao", "Cheng Ru Group"),
    ("Zheng Xin", "Cheng Ru Group"),
    ("Feng Lei", "Cheng Ru Group"),
    ("Ma Jiaqi", "Marketing Department"),
    ("Han Bo", "Marketing Department"),
    ("Xu Ying", "Marketing Department"),
    ("Gao Ming", "Marketing Department"),
    ("Li Bin", "Finance Department"),
    ("Tang Yue", "Finance Department"),
    ("Deng Hui", "Finance Department"),
    ("Cao Yu", "Finance Department"),
)

# Preset prizes: (name, quantity, associated lottery person or None)
DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
)
