"""Built-in default participant list and preset prizes."""

# (name, department)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Zhang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Wang Fang", "Product Department"),
    ("Zhao Lei", "Product Department"),
    ("Sun Hao", "Marketing Department"),
    ("Zhou Min", "Marketing Department"),
    ("Wu Tao", "Operations Department"),
    ("Zheng Xin", "Operations Department"),
    ("Huang Jing", "Finance Department"),
    ("Xu Ming", "Finance Department"),
    ("Gao Yuan", "Cheng Ru Group"),
    ("Lin Qiao", "Cheng Ru Group"),
    ("He Ling", "Operations Department"),
    ("Luo Jie", "Finance Department"),
]

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 3, [], "Chen Qixian"),
    ("Technology Department Exclusive Coupon", 1, ["Product Department"], None),
    ("Second Prize - Shopping Cards", 2, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, ["Technology Department"], "Ma Jiaqi"),
    ("Special Prize - Lunch Voucher", 2, [], "Li Bin"),
]
