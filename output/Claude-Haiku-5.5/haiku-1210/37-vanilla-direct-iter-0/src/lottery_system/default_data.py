"""Built-in default data for the team building lottery."""

# Each line: "Name,Department Group"
DEFAULT_USER_LINES: list[str] = [
    "Zhang San,Technology Department",
    "Li Si,Product Department",
    "Wang Wu,Marketing Department",
    "Zhao Liu,Cheng Ru Group",
    "Li Bin,Human Resources Department",
    "Chen Qixian,Finance Department",
    "Jin Duo,Technology Department",
    "Ma Jiaqi,Cheng Ru Group",
    "Sun Qi,Product Department",
    "Zhou Ba,Cheng Ru Group",
    "Wu Jiu,Marketing Department",
    "Zheng Shi,Operations Department",
    "Feng Yi,Cheng Ru Group",
    "Chu Er,Product Department",
]

# Each item: (prize name, quantity, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, str]] = [
    ("Third Prize - Movie Tickets", 3, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 2, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, "Ma Jiaqi"),
]
