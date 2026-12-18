"""Built-in default data: team building list and preset prizes."""

# Format: "Name,Department Group" per line.
DEFAULT_TEAM_LIST = """\
Zhang San,Technology Department
Li Si,Product Department
Wang Wu,Marketing Department
Zhao Liu,Finance Department
Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Technology Department
Li Bin,Human Resources Department
Liu Yang,Cheng Ru Group
Wu Hao,Cheng Ru Group
Sun Ming,Cheng Ru Group
He Ling,Cheng Ru Group
Gao Fei,Cheng Ru Group
Zhou Jing,Product Department
Xu Lei,Marketing Department
Hu Tao,Finance Department
Guo Ya,Human Resources Department
Lin Mei,Technology Department
Luo Qiang,Product Department
Song Yu,Marketing Department
Tang Hui,Finance Department
Feng Chao,Technology Department
"""

# Tuples: (prize name, quantity, avoid groups, associated drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("Technology Department Exclusive Coupon", 2, ["Product Department"], "Ma Jiaqi"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Li Bin"),
]
