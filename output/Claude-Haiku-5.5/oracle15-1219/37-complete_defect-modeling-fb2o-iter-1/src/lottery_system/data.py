"""Built-in default data for the team building lottery system."""

# (name, department group)
DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Product Department"),
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Li Bin", "Marketing Department"),
    ("Zhang San", "Technology Department"),
    ("Wang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Tang Rui", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Hao", "Product Department"),
    ("Zhou Jie", "Product Department"),
    ("Wu Lei", "Cheng Ru Group"),
    ("Zheng Xin", "Cheng Ru Group"),
    ("Feng Yu", "Cheng Ru Group"),
    ("Chen Lu", "Cheng Ru Group"),
    ("Xu Ming", "Marketing Department"),
    ("Hu Fang", "Marketing Department"),
    ("Han Bo", "Marketing Department"),
    ("Guo Jing", "Human Resources Department"),
    ("He Qing", "Human Resources Department"),
    ("Lin Tao", "Human Resources Department"),
    ("Gao Yan", "Finance Department"),
    ("Luo Mei", "Finance Department"),
    ("Song Kai", "Finance Department"),
]

# (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
