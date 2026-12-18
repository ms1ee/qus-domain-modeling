"""Built-in default data: names of special lottery persons, default list and prizes."""

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
CHENG_RU_GROUP = "Cheng Ru Group"

DEFAULT_LIST_LINES: list[str] = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Operations Department",
    "Li Bin,Cheng Ru Group",
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Product Department",
    "Zhao Liu,Cheng Ru Group",
    "Sun Qi,Cheng Ru Group",
    "Zhou Ba,Marketing Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Finance Department",
    "Feng Yi,Finance Department",
    "Chu Er,Human Resources Department",
    "Wei San,Operations Department",
    "Jiang Si,Cheng Ru Group",
    "Shen Wu,Technology Department",
    "Han Liu,Product Department",
    "Yang Qi,Marketing Department",
    "Zhu Ba,Operations Department",
]

# (prize name, quantity)
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]
