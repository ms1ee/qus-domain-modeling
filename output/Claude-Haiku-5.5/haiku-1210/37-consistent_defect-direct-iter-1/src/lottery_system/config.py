"""Built-in configuration data: lottery persons, default prizes and default participant list."""

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

LOTTERY_PERSONS = (CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN)

# (prize name, quantity, associated lottery person)
DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
)

# Built-in team building list. Format: "Name,Department Group"
DEFAULT_USER_LINES = (
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Qian Qi,Technology Department",
    "Chen Qixian,Product Department",
    "Jin Duo,Product Department",
    "Liu Fang,Product Department",
    "Gao Yang,Product Department",
    "Lin Xiao,Product Department",
    "Ma Jiaqi,Operations Department",
    "Wu Hao,Cheng Ru Group",
    "Sun Ming,Cheng Ru Group",
    "Zhou Yu,Cheng Ru Group",
    "Huang Lei,Cheng Ru Group",
    "Xu Jing,Cheng Ru Group",
    "Li Bin,Marketing Department",
    "Tang Yan,Marketing Department",
    "Han Bo,Marketing Department",
    "Feng Jie,Marketing Department",
    "He Ping,HR Department",
    "Guo Qiang,HR Department",
    "Luo Min,Finance Department",
    "Song Tao,Finance Department",
    "Zheng Hui,Finance Department",
)
