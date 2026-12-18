"""Built-in default team building list and prize library."""

from lottery_system.constants import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    PRODUCT_DEPARTMENT,
)

# Each line: Name,Department
DEFAULT_USER_LINES: list[str] = [
    "Li Bin,Technology Department",
    "Zhang Wei,Technology Department",
    "Wang Fang,Technology Department",
    "Liu Yang,Technology Department",
    "Chen Qixian,Product Department",
    "Zhao Min,Product Department",
    "Sun Hao,Product Department",
    "Zhou Ting,Product Department",
    "Jin Duo,Marketing Department",
    "Wu Lei,Marketing Department",
    "Xu Na,Marketing Department",
    "Ma Jiaqi,Operations Department",
    "Hu Jun,Cheng Ru group",
    "Guo Yan,Cheng Ru group",
    "He Qiang,Cheng Ru group",
    "Lin Xia,Cheng Ru group",
    "Gao Peng,Finance Department",
    "Luo Mei,Finance Department",
    "Song Tao,Human Resources Department",
    "Tang Li,Human Resources Department",
]

# Each entry: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], None),
    ("Second Prize - Shopping Cards", 3, [], CHEN_QIXIAN),
    ("Technology Department Exclusive Coupon", 2, [PRODUCT_DEPARTMENT], JIN_DUO),
    ("Special Prize - Cheng Ru Group Gift", 2, [], MA_JIAQI),
    ("First Prize - 1 Day Annual Leave", 1, [], LI_BIN),
]
