"""Built-in default data: team member list and preset prizes."""

DEFAULT_MEMBERS: list[tuple[str, str]] = [
    ("Chen Qixian", "Technology Department"),
    ("Jin Duo", "Marketing Department"),
    ("Ma Jiaqi", "Operations Department"),
    ("Li Bin", "Design Department"),
    ("Zhang Wei", "Technology Department"),
    ("Wang Fang", "Product Department"),
    ("Liu Yang", "Product Department"),
    ("Zhao Min", "Cheng Ru Group"),
    ("Sun Lei", "Cheng Ru Group"),
    ("Zhou Jing", "Cheng Ru Group"),
    ("Wu Hao", "Cheng Ru Group"),
    ("Zheng Ting", "Cheng Ru Group"),
    ("Xu Ming", "Finance Department"),
    ("Hu Ye", "Finance Department"),
    ("Guo Xin", "Marketing Department"),
    ("He Qian", "Operations Department"),
    ("Lin Shan", "Design Department"),
    ("Gao Yue", "Technology Department"),
    ("Luo Peng", "Product Department"),
    ("Song Yu", "Marketing Department"),
    ("Tang Hui", "Operations Department"),
    ("Han Bo", "Finance Department"),
    ("Feng Lan", "Design Department"),
    ("Deng Kai", "Technology Department"),
]

DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": [],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
    },
]
