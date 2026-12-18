"""Built-in default team building participant list and preset prize library."""

# (name, department group)
DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Chen Qixian", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Jin Duo", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Li Bin", "Marketing Department"),
    ("Wu Jiu", "Marketing Department"),
    ("Zheng Shi", "Marketing Department"),
    ("Xu Yi", "Marketing Department"),
    ("Ma Jiaqi", "Operations Department"),
    ("Hu Er", "Operations Department"),
    ("Guo San", "Operations Department"),
    ("Lin Si", "Finance Department"),
    ("He Wu", "Finance Department"),
    ("Gao Liu", "Finance Department"),
    ("Cheng Yuan", "Cheng Ru Group"),
    ("Cheng Xi", "Cheng Ru Group"),
    ("Cheng Ming", "Cheng Ru Group"),
    ("Cheng Hao", "Cheng Ru Group"),
]

# (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
