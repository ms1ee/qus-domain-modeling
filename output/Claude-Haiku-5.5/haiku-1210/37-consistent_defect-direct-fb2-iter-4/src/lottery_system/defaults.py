"""Built-in default team building list and preset prizes."""

DEFAULT_USERS: list[tuple[str, str]] = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", "Operations Department"),
    ("Zheng Shi", "Operations Department"),
    ("Chen Qixian", "Cheng Ru Group"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Xu Ming", "Cheng Ru Group"),
    ("Gao Yan", "Cheng Ru Group"),
    ("Guo Lei", "Marketing Department"),
    ("Lin Mei", "Marketing Department"),
    ("Liu Fang", "HR Department"),
    ("Hu Ting", "HR Department"),
    ("Song Yu", "Finance Department"),
    ("He Jun", "Finance Department"),
]

# (name, quantity) in default addition order.
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]
