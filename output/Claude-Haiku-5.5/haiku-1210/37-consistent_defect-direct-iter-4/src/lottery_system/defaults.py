"""Built-in default data: team building list and preset prizes."""

from __future__ import annotations

# (name, department)
DEFAULT_TEAM_LIST: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Gao Ming", "Technology Department"),
    ("Chen Qixian", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Lin Xiao", "Product Department"),
    ("Sun Qi", "Marketing Department"),
    ("Zhou Ba", "Marketing Department"),
    ("Zhu Hao", "Marketing Department"),
    ("Jin Duo", "Marketing Department"),
    ("Wu Jiu", "Human Resources Department"),
    ("Zheng Shi", "Finance Department"),
    ("Xu Jing", "Finance Department"),
    ("Li Bin", "Operations Department"),
    ("Huang Wei", "Operations Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Liu Yang", "Cheng Ru Group"),
    ("Yang Fan", "Cheng Ru Group"),
]

# (name, quantity) in default addition order
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 2),
]
