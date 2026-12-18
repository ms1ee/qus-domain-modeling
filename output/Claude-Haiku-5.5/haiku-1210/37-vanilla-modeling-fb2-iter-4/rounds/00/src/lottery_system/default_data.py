"""Built-in default team building participant list and preset prizes."""

# (Name, Department Group)
DEFAULT_PARTICIPANTS = [
    ("Zhang San", "Technology Department"),
    ("Li Hua", "Technology Department"),
    ("Wang Lei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Chen Jie", "Technology Department"),
    ("Zhao Min", "Product Department"),
    ("Sun Ping", "Product Department"),
    ("Zhou Yu", "Product Department"),
    ("Wu Hao", "Product Department"),
    ("Li Bin", "Product Department"),
    ("Xu Fan", "Cheng Ru Group"),
    ("He Lin", "Cheng Ru Group"),
    ("Gao Xin", "Cheng Ru Group"),
    ("Lin Mei", "Cheng Ru Group"),
    ("Song Yan", "Marketing Department"),
    ("Chen Qixian", "Marketing Department"),
    ("Hu Tao", "Operations Department"),
    ("Guo Qiang", "Operations Department"),
    ("Luo Jing", "Finance Department"),
    ("Jin Duo", "Finance Department"),
    ("Ma Jiaqi", "Human Resources Department"),
]

# Preset prizes: name, quantity, avoid groups, associated lottery person
DEFAULT_PRIZES = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": ["Product Department"],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": ["Technology Department"],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
    },
]
