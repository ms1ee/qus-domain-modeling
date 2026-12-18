"""Built-in default team building participant list and preset prize library."""

# Format: "Name,Department Group" (";" is also accepted as separator)
DEFAULT_PARTICIPANT_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Technology Department",
    "Wang Wu,Technology Department",
    "Zhao Liu,Technology Department",
    "Sun Qi,Product Department",
    "Zhou Ba,Product Department",
    "Wu Jiu,Product Department",
    "Zheng Shi,Product Department",
    "Chen Qixian,Cheng Ru Group",
    "Jin Duo,Cheng Ru Group",
    "Ma Jiaqi,Cheng Ru Group",
    "Liu Yi,Cheng Ru Group",
    "Li Bin,Marketing Department",
    "Huang Ming,Marketing Department",
    "Lin Xia,Marketing Department",
    "Zhu Hao,Marketing Department",
    "He Yu,Operations Department",
    "Guo Lei,Operations Department",
    "Xu Jing,Operations Department",
    "Gao Yang,Operations Department",
    "Luo Mei,Finance Department",
    "Song Tao,Finance Department",
    "Tang Yan,Finance Department",
    "Han Bo,Finance Department",
]

# (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 6, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 4, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]
