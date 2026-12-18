"""Built-in default team building participant list and preset prizes."""

# Each line: "Name,Department Group"
DEFAULT_LIST_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Product Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Marketing Department",
    "Feng Yi,Marketing Department",
    "Chen Ming,Human Resources Department",
    "Liu Hao,Human Resources Department",
    "Yang Lan,Finance Department",
    "Huang Mei,Finance Department",
    "Chen Qixian,Cheng Ru group",
    "Jin Duo,Cheng Ru group",
    "Ma Jiaqi,Cheng Ru group",
    "Li Bin,Cheng Ru group",
    "Xu Ning,Cheng Ru group",
]

# Preset prizes: (name, quantity)
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 1),
]
