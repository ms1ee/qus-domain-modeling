"""Built-in default team building participant list and preset prizes."""

# (name, department)
DEFAULT_USERS = [
    ("Chen Qixian", "Technology Department"),
    ("Zhang Wei", "Technology Department"),
    ("Liu Yang", "Technology Department"),
    ("Wang Hao", "Technology Department"),
    ("Sun Lei", "Technology Department"),
    ("Li Bin", "Product Department"),
    ("Zhao Min", "Product Department"),
    ("Zhou Jing", "Product Department"),
    ("Wu Tao", "Product Department"),
    ("Jin Duo", "Marketing Department"),
    ("Xu Fang", "Marketing Department"),
    ("Hu Jun", "Marketing Department"),
    ("Guo Na", "Marketing Department"),
    ("Ma Jiaqi", "Human Resources Department"),
    ("Lin Xia", "Human Resources Department"),
    ("He Ming", "Human Resources Department"),
    ("Cheng Ru", "Cheng Ru Group"),
    ("Gao Yan", "Cheng Ru Group"),
    ("Luo Feng", "Cheng Ru Group"),
    ("Song Ting", "Cheng Ru Group"),
    ("Tang Bo", "Cheng Ru Group"),
    ("Han Mei", "Operations Department"),
    ("Feng Kai", "Operations Department"),
    ("Deng Yu", "Operations Department"),
    ("Cao Li", "Operations Department"),
    ("Peng Hui", "Finance Department"),
    ("Yuan Qing", "Finance Department"),
    ("Su Jie", "Finance Department"),
    ("Ding Lei", "Finance Department"),
]

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 10, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, [], "Jin Duo"),
    ("Technology Department Exclusive Coupon", 3, ["Product Department"], "Li Bin"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]
