"""Built-in default data: team building participant list and preset prize library."""

from lottery_system.constants import CHEN_QIXIAN, JIN_DUO, MA_JIAQI

# Each line: "Name,Department Group"
DEFAULT_USER_LINES: list[str] = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Marketing Department",
    "Ma Jiaqi,Product Department",
    "Li Bin,Operations Department",
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Cheng Ru Group",
    "Zheng Shi,Cheng Ru Group",
    "Feng Yi,Cheng Ru Group",
    "Chu Er,Cheng Ru Group",
    "Wei San,Cheng Ru Group",
    "Jiang Si,Marketing Department",
    "Shen Wu,Marketing Department",
    "Han Liu,Human Resources Department",
    "Yang Qi,Human Resources Department",
    "Zhu Ba,Finance Department",
    "Qin Jiu,Finance Department",
    "Xu Shi,Operations Department",
    "Lu Yi,Operations Department",
    "He Er,Finance Department",
]

# Each entry: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 10, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 5, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]
