"""Static configuration: built-in participant list, default prize library and rule constants."""

from __future__ import annotations

# Special names referenced by lottery rules.
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

# Department group protected by the fallback rule.
CHENG_RU_GROUP = "Cheng Ru Group"

# Built-in team building list: (name, department)
DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Zhang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Sun Lei", "Technology Department"),
    ("He Jun", "Technology Department"),
    ("Li Bin", "Product Department"),
    ("Zhao Min", "Product Department"),
    ("Qian Hui", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Chen Qixian", "Operations Department"),
    ("Xu Ning", "Operations Department"),
    ("Lin Xiao", "Operations Department"),
    ("Guo Peng", "Operations Department"),
    ("Jin Duo", "HR Department"),
    ("Shi Yan", "HR Department"),
    ("Tang Rui", "HR Department"),
    ("Ma Jiaqi", "Marketing Department"),
    ("Feng Yu", "Marketing Department"),
    ("Han Bo", "Marketing Department"),
    ("Deng Lu", "Marketing Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Gao Ming", "Cheng Ru Group"),
    ("Hu Ting", "Cheng Ru Group"),
    ("Zhou Ye", "Cheng Ru Group"),
    ("Yuan Qi", "Cheng Ru Group"),
]

# Default prize library: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 10, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 5, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 2, [], MA_JIAQI),
]
