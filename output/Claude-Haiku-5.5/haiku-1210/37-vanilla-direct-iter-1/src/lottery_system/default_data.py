"""Built-in default data: team building participant list and preset prize library."""

# (name, department group)
DEFAULT_USERS = [
    # Technology Department
    ("Zhang San", "Technology Department"),
    ("Li Si", "Technology Department"),
    ("Wang Wu", "Technology Department"),
    ("Zhao Liu", "Technology Department"),
    # Product Department
    ("Li Bin", "Product Department"),
    ("Shen Jie", "Product Department"),
    ("Cao Ran", "Product Department"),
    ("Peng Yu", "Product Department"),
    # Cheng Ru Group
    ("Ma Jiaqi", "Cheng Ru Group"),
    ("Xu Ming", "Cheng Ru Group"),
    ("Gao Yan", "Cheng Ru Group"),
    ("Lin Feng", "Cheng Ru Group"),
    # Operations Department
    ("Chen Qixian", "Operations Department"),
    ("Han Xue", "Operations Department"),
    ("Liu Yang", "Operations Department"),
    ("Song Ting", "Operations Department"),
    # Marketing Department
    ("Jin Duo", "Marketing Department"),
    ("Deng Hao", "Marketing Department"),
    ("Fan Lei", "Marketing Department"),
    ("Tang Mei", "Marketing Department"),
]

# (prize name, quantity, avoid groups, associated lottery person or None)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, ["Product Department"], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]
