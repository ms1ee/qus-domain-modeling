"""Built-in default participant list and preset prize library."""

DEFAULT_PARTICIPANTS: list[tuple[str, str]] = [
    # Technology Department
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Technology Department"),
    ("Sun Qi", "Technology Department"),
    # Product Department
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", "Product Department"),
    ("Zheng Shi", "Product Department"),
    ("Chen Qixian", "Product Department"),
    # Cheng Ru Group
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Cheng Xiaoyu", "Cheng Ru Group"),
    ("Ruan Min", "Cheng Ru Group"),
    ("Cheng Hao", "Cheng Ru Group"),
    # Marketing Department
    ("Jin Duo", "Marketing Department"),
    ("Lu Yan", "Marketing Department"),
    ("Hu Fei", "Marketing Department"),
    ("Gao Ming", "Marketing Department"),
    # Human Resources Department
    ("Xu Lan", "Human Resources Department"),
    ("Tang Ya", "Human Resources Department"),
    ("Feng Jie", "Human Resources Department"),
    # Finance Department
    ("Li Bin", "Finance Department"),
    ("Han Bo", "Finance Department"),
    ("Shen Ke", "Finance Department"),
    ("Deng Yu", "Finance Department"),
]

DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
        "level": 3,
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": [],
        "associated_drawer": "Jin Duo",
        "level": 2,
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
        "level": 1,
    },
]
