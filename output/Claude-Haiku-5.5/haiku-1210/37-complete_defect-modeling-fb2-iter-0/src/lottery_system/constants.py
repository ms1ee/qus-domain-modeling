"""Shared constants: built-in participant list, preset prizes and special rule names."""

CHENG_RU_GROUP = "Cheng Ru Group"

DRAWER_CHEN_QIXIAN = "Chen Qixian"
DRAWER_JIN_DUO = "Jin Duo"
DRAWER_MA_JIAQI = "Ma Jiaqi"
DRAWER_LI_BIN = "Li Bin"

# (name, department group)
DEFAULT_USERS = (
    ("Zhang San", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Sun Hao", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Zhou Jie", "Product Department"),
    ("Wu Lei", "Product Department"),
    ("Li Na", "Product Department"),
    ("Qian Hui", "Marketing Department"),
    ("He Ping", "Marketing Department"),
    ("Gao Yan", "Marketing Department"),
    ("Xu Tao", "Marketing Department"),
    ("Han Bo", "Finance Department"),
    ("Tang Yu", "Finance Department"),
    ("Feng Lin", "Finance Department"),
    ("Chen Qixian", CHENG_RU_GROUP),
    ("Jin Duo", CHENG_RU_GROUP),
    ("Ma Jiaqi", CHENG_RU_GROUP),
    ("Li Bin", CHENG_RU_GROUP),
    ("Shen Xin", CHENG_RU_GROUP),
)

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 5, (), DRAWER_CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, (), DRAWER_JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, (), DRAWER_MA_JIAQI),
)
