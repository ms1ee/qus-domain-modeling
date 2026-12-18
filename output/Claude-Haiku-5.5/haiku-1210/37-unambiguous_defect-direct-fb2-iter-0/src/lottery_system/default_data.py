"""Built-in default participant list and preset prizes."""

# (name, department)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Marketing Department"),
    ("Jin Duo", "Product Department"),
    ("Li Bin", "Technology Department"),
    ("Ma Jiaqi", "Operations Department"),
    ("Zhang Wei", "Cheng Ru Group"),
    ("Liu Yang", "Cheng Ru Group"),
    ("Wang Fang", "Cheng Ru Group"),
    ("Zhao Lei", "Cheng Ru Group"),
    ("Sun Min", "Cheng Ru Group"),
    ("Zhou Jing", "Cheng Ru Group"),
    ("Wu Hao", "Technology Department"),
    ("Xu Ting", "Technology Department"),
    ("Hu Jun", "Technology Department"),
    ("Guo Yan", "Technology Department"),
    ("Lin Feng", "Product Department"),
    ("He Xin", "Product Department"),
    ("Gao Yue", "Product Department"),
    ("Luo Mei", "Product Department"),
    ("Song Tao", "Marketing Department"),
    ("Tang Li", "Marketing Department"),
    ("Han Bo", "Human Resources Department"),
    ("Feng Qian", "Human Resources Department"),
    ("Cao Rui", "Finance Department"),
    ("Deng Hui", "Finance Department"),
    ("Xie Ping", "Operations Department"),
    ("Peng Yu", "Operations Department"),
]

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 6, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 4, [], "Jin Duo"),
    ("Technology Department Exclusive Coupon", 2, ["Product Department"], "Li Bin"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
