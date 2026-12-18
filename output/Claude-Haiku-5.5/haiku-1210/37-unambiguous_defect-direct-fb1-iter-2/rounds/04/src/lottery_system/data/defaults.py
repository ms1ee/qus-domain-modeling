"""Built-in default participant list and default prize library."""
from __future__ import annotations

# (name, department group)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Operations Department"),
    ("Jin Duo", "Marketing Department"),
    ("Ma Jiaqi", "Human Resources Department"),
    ("Li Bin", "Technology Department"),
    ("Zhang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Wang Fang", "Technology Department"),
    ("Chen Hao", "Technology Department"),
    ("Zhao Lei", "Product Department"),
    ("Sun Mei", "Product Department"),
    ("Zhou Jie", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Xu Ning", "Product Department"),
    ("Hu Yan", "Cheng Ru group"),
    ("Guo Peng", "Cheng Ru group"),
    ("Lin Xiao", "Cheng Ru group"),
    ("He Jun", "Cheng Ru group"),
    ("Gao Lan", "Cheng Ru group"),
    ("Luo Ming", "Marketing Department"),
    ("Song Ya", "Marketing Department"),
    ("Tang Qiang", "Marketing Department"),
    ("Han Bing", "Operations Department"),
    ("Feng Shuo", "Operations Department"),
    ("Deng Hui", "Finance Department"),
    ("Xie Rui", "Finance Department"),
    ("Cao Yu", "Human Resources Department"),
    ("Peng Li", "Finance Department"),
]

# (prize name, quantity) in default round order (addition order)
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 2),
]
