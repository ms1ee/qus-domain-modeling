"""Built-in default data: team building participant list and preset prize library."""

DEFAULT_USERS_TEXT = """\
Zhang Wei,Technology Department
Wang Fang,Technology Department
Li Bin,Technology Department
Liu Yang,Technology Department
Chen Hao,Technology Department
Zhao Min,Product Department
Sun Lei,Product Department
Chen Qixian,Product Department
Zhou Jie,Product Department
Wu Tao,Product Department
Jin Duo,Cheng Ru Group
Ma Jiaqi,Cheng Ru Group
Xu Ning,Cheng Ru Group
Hu Jun,Cheng Ru Group
Guo Yan,Cheng Ru Group
Lin Feng,Cheng Ru Group
He Xin,Sales Department
Gao Ming,Sales Department
Luo Hui,Sales Department
Song Ya,Sales Department
Tang Li,Sales Department
Han Bo,Sales Department
Feng Qian,HR Department
Deng Rui,HR Department
Cao Yu,HR Department
Peng Kai,Finance Department
Yuan Jing,Finance Department
Xiao Chen,Finance Department
Dong Lan,Operations Department
Fan Hao,Operations Department
"""

# (name, quantity, avoid_groups, associated_drawer)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 10, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
    ("Technology Department Exclusive Coupon", 3, ["Product Department"], None),
]
