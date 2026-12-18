"""Built-in default team building list and preset prize library."""

from __future__ import annotations


# (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Li Bin", "Operations Department"),
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "HR Department"),
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", "Marketing Department"),
    ("Zheng Shi", "Marketing Department"),
    ("Feng Yi", "Marketing Department"),
    ("Chen Er", "Finance Department"),
    ("Chu San", "Finance Department"),
    ("Wei Si", "Finance Department"),
    ("Jiang Wu", "Cheng Ru Group"),
    ("Shen Liu", "Cheng Ru Group"),
    ("Han Qi", "Cheng Ru Group"),
    ("Yang Ba", "Cheng Ru Group"),
    ("Zhu Jiu", "Operations Department"),
    ("Qin Shi", "HR Department"),
    ("Xu Yi", "HR Department"),
    ("Lu Er", "Operations Department"),
]


# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 10, [], "Li Bin"),
    ("Second Prize - Shopping Cards", 5, ["Product Department"], "Chen Qixian"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]
