"""Built-in default participant list and preset prize library."""

# (name, department group)
DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Product Department"),
    ("Sun Qi", "Product Department"),
    ("Zhou Ba", "Product Department"),
    ("Wu Jiu", "Marketing Department"),
    ("Zheng Shi", "Marketing Department"),
    ("Chen Qixian", "Management Office"),
    ("Jin Duo", "Management Office"),
    ("Ma Jiaqi", "Management Office"),
    ("Li Bin", "Operations Department"),
    ("Liu Yang", "Operations Department"),
    ("Gao Lei", "Finance Department"),
    ("Lin Mei", "Finance Department"),
    ("Huang Tao", "Human Resources Department"),
    ("Xu Ning", "Human Resources Department"),
    ("Zhu Hao", "Cheng Ru group"),
    ("Hu Fei", "Cheng Ru group"),
    ("Guo Ya", "Cheng Ru group"),
]

# Preset prize library (added in lottery order, low level to high level by default).
DEFAULT_PRIZES = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 3,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 2,
        "avoid_groups": ["Product Department"],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
    },
]
