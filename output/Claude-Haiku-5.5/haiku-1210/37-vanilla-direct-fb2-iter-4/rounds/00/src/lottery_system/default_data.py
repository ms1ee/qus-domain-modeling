"""Built-in default data for participants and prizes."""

# (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Zhou Yu", "Technology Department"),
    ("Wu Hao", "Technology Department"),
    ("Sun Lei", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Liu Fang", "Product Department"),
    ("He Ming", "Product Department"),
    ("Xu Ting", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Gao Yang", "Cheng Ru Group"),
    ("Lin Xia", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Zhao Qian", "Marketing Department"),
    ("Huang Rui", "Marketing Department"),
    ("Zheng Mei", "Marketing Department"),
    ("Zhang San", "Finance Department"),
    ("Qian Hong", "Finance Department"),
    ("Feng Jun", "Finance Department"),
    ("Shen Yue", "Finance Department"),
    ("Han Bo", "Human Resources Department"),
    ("Tang Li", "Human Resources Department"),
    ("Cao Kai", "Human Resources Department"),
    ("Deng Yan", "Human Resources Department"),
]

# (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 6, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
