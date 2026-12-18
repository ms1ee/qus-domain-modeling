"""Built-in default data: team building participant list and preset prizes."""

# (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Zheng Shi", "Technology Department"),
    ("Wang Wu", "Product Department"),
    ("Zhao Liu", "Product Department"),
    ("Li Bin", "Marketing Department"),
    ("Chen Qixian", "Cheng Ru group"),
    ("Jin Duo", "Human Resources Department"),
    ("Ma Jiaqi", "Cheng Ru group"),
    ("Sun Qi", "Finance Department"),
    ("Zhou Ba", "Cheng Ru group"),
    ("Wu Jiu", "Operations Department"),
]

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 4, [], None),
    ("Second Prize - Shopping Cards", 2, [], None),
    ("First Prize - 1 Day Annual Leave", 1, [], None),
]
