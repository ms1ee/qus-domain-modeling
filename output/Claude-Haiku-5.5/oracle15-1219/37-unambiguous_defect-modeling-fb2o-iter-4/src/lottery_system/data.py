"""Built-in default data: participant list and preset prizes."""

from lottery_system.config import CHEN_QIXIAN, JIN_DUO, MA_JIAQI

# Line-based format: "Name,Department". Lines starting with '#' are comments.
DEFAULT_LIST_LINES: list[str] = [
    "# Built-in team building participant list. Format: Name,Department",
    "Li Bin,Technology Department",
    "Chen Qixian,Product Department",
    "Jin Duo,Operations Department",
    "Ma Jiaqi,Finance Department",
    "Zhang Wei,Technology Department",
    "Wang Fang,Technology Department",
    "Yu Kai,Technology Department",
    "Liu Yang,Product Department",
    "Zhao Min,Product Department",
    "Sun Lei,Marketing Department",
    "Zhou Jing,Marketing Department",
    "Peng Li,Marketing Department",
    "Wu Hao,Operations Department",
    "Zheng Xin,Operations Department",
    "Feng Tao,Finance Department",
    "Chen Mei,Finance Department",
    "Lu Qian,Finance Department",
    "Xu Ran,Cheng Ru Group",
    "Han Bo,Cheng Ru Group",
    "Lin Yue,Cheng Ru Group",
    "Tang Yi,Cheng Ru Group",
    "Gao Ping,Cheng Ru Group",
    "Deng Hui,Cheng Ru Group",
    "Xie Lan,Cheng Ru Group",
    "Song Jie,Cheng Ru Group",
]

# (prize name, quantity, associated lottery person) in default addition order.
DEFAULT_PRIZES: list[tuple[str, int, str]] = [
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
]
