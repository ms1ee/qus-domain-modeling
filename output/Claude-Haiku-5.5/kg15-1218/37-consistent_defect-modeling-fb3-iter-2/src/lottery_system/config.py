"""Constants and built-in data for the lottery system."""

CHENG_RU_GROUP = "Cheng Ru Group"
PRODUCT_DEPARTMENT = "Product Department"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Built-in team building participant list. Format: "Name;Department Group"
DEFAULT_USER_LINES = [
    "Zhang San;Technology Department",
    "Li Si;Technology Department",
    "Wang Wu;Technology Department",
    "Ma Jiaqi;Technology Department",
    "Zhao Liu;Product Department",
    "Sun Qi;Product Department",
    "Zhou Ba;Product Department",
    "Jin Duo;Product Department",
    "Wu Jiu;Cheng Ru Group",
    "Zheng Shi;Cheng Ru Group",
    "Chen Qixian;Cheng Ru Group",
    "Li Bin;Finance Department",
    "He Jing;Finance Department",
    "Xu Hua;Finance Department",
    "Liu Yang;Marketing Department",
    "Gao Ming;Marketing Department",
    "Lin Fan;Human Resources Department",
    "Huang Lei;Human Resources Department",
    "Guo Wei;Operations Department",
    "Ma Li;Operations Department",
]

# Preset prize library: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [PRODUCT_DEPARTMENT], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], LI_BIN),
    ("Technology Department Exclusive Coupon", 2, [PRODUCT_DEPARTMENT], MA_JIAQI),
]
