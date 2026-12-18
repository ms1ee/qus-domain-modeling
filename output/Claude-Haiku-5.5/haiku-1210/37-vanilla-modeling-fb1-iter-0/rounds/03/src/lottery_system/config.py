"""Constants and built-in default data for the lottery system."""

from __future__ import annotations

# Department group whose members receive the fallback (Cheng Ru group protection).
CHENG_RU_GROUP = "Cheng Ru group"

# Lottery person with the special rule (only previous winners are filtered).
SPECIAL_DRAWER = "Li Bin"

# Lottery persons whose consecutive draw results drive the fallback mechanism.
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")

# Lottery person whose prize pool is forcibly limited by the fallback mechanism.
FALLBACK_DRAWER = "Ma Jiaqi"

# Lottery persons offered as choices when configuring a prize.
KNOWN_DRAWERS = ("Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin")

# Built-in team building participant list, one "Name,Department Group" per line.
DEFAULT_LIST_LINES = [
    "Chen Qixian,Technology Department",
    "Jin Duo,Product Department",
    "Ma Jiaqi,Finance Department",
    "Li Bin,Marketing Department",
    "Cheng Ru,Cheng Ru group",
    "Wang Lei,Technology Department",
    "Liu Yang,Technology Department",
    "Zhang San,Technology Department",
    "Li Na,Product Department",
    "Zhao Min,Product Department",
    "Sun Hao,Product Department",
    "Zhou Jie,Finance Department",
    "Wu Fan,Finance Department",
    "Zheng Xue,Finance Department",
    "Chen Lu,Marketing Department",
    "Huang Mei,Marketing Department",
    "Xu Tao,Marketing Department",
    "He Yan,Human Resources Department",
    "Gao Feng,Human Resources Department",
    "Lin Qiao,Human Resources Department",
    "Luo Jing,Cheng Ru group",
    "Song Wei,Cheng Ru group",
    "Tang Ying,Cheng Ru group",
    "Han Bo,Operations Department",
]

# Preset prizes: (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 3, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 2, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]

EXPORT_HEADER = ["Name", "Department", "Prize Name", "Winning Time"]
