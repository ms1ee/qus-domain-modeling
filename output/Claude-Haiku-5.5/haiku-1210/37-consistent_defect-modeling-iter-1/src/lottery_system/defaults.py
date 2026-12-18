"""Built-in default participant list and preset prizes."""

from __future__ import annotations

# Each line: "Name;Department Group"
DEFAULT_LIST_LINES: list[str] = [
    "Zhang San;Technology Department",
    "Li Si;Technology Department",
    "Wei San;Technology Department",
    "Wang Wu;Product Department",
    "Zhao Liu;Product Department",
    "Jiang Si;Product Department",
    "Chen Qixian;Marketing Department",
    "Chu Er;Marketing Department",
    "Jin Duo;Cheng Ru Group",
    "Sun Qi;Cheng Ru Group",
    "Zhou Ba;Cheng Ru Group",
    "Shen Wu;Cheng Ru Group",
    "Ma Jiaqi;Operations Department",
    "Li Bin;Operations Department",
    "Han Liu;Operations Department",
    "Wu Jiu;Finance Department",
    "Zheng Shi;Finance Department",
    "Yang Qi;Finance Department",
    "Feng Yi;Human Resources Department",
    "Zhu Ba;Human Resources Department",
]

# Each entry: (prize name, quantity, avoidance groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 10, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Li Bin"),
]
