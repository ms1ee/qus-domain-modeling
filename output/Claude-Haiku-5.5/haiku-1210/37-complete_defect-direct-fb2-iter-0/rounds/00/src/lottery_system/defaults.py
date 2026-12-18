"""Built-in default data for the team building lottery."""

from __future__ import annotations

CHENG_RU_GROUP = "Cheng Ru Group"

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"

# (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Li Bin", "Technology Department"),
    ("Chen Qixian", "Product Department"),
    ("Jin Duo", "Marketing Department"),
    ("Ma Jiaqi", "Human Resources Department"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Product Department"),
    ("Wang Wu", "Cheng Ru Group"),
    ("Zhao Liu", "Cheng Ru Group"),
    ("Sun Qi", "Finance Department"),
    ("Zhou Ba", "Finance Department"),
    ("Wu Jiu", "Operations Department"),
    ("Zheng Shi", "Operations Department"),
    ("Feng Yi", "Cheng Ru Group"),
    ("Chu Er", "Marketing Department"),
    ("Wei San", "Technology Department"),
    ("Jiang Si", "Product Department"),
    ("Shen Wu", "Cheng Ru Group"),
    ("Han Liu", "Design Department"),
    ("Yang Qi", "Design Department"),
    ("Zhu Ba", "Customer Service Department"),
]

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], LI_BIN),
    ("Second Prize - Shopping Cards", 3, [], CHEN_QIXIAN),
    ("Technology Department Exclusive Coupon", 2, ["Product Department"], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]
