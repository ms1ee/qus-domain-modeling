"""Built-in default participant list and preset prizes."""

DEFAULT_USER_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Product Department",
    "Zheng Shi,Marketing Department",
    "Qian Yi,Marketing Department",
    "Feng Er,Marketing Department",
    "Chu San,Finance Department",
    "Wei Si,Finance Department",
    "Shen Wu,Finance Department",
    "Han Liu,Human Resources Department",
    "Yang Qi,Human Resources Department",
    "Liu Yang,Cheng Ru Group",
    "Gao Ming,Cheng Ru Group",
    "Xu Hao,Cheng Ru Group",
    "Hu Tao,Cheng Ru Group",
    "Chen Qixian,Administration Department",
    "Jin Duo,Administration Department",
    "Ma Jiaqi,Administration Department",
    "Li Bin,Administration Department",
]

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 6, [], None),
    ("Second Prize - Shopping Cards", 3, [], "Chen Qixian"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Li Bin"),
]
