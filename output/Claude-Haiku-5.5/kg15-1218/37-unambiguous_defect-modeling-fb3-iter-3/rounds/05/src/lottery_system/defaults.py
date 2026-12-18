"""Built-in default data: team building participant list and preset prizes."""

# Format: Name,Department   (lines starting with '#' and blank lines are ignored)
DEFAULT_LIST_TEXT = """\
# Name,Department
Chen Qixian,Technology Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Hao,Technology Department
Sun Lei,Technology Department
Jin Duo,Product Department
Zhou Min,Product Department
Wu Tao,Product Department
Xu Ning,Product Department
Hu Jun,Product Department
Ma Jiaqi,Cheng Ru Group
Ye Ling,Cheng Ru Group
Gao Yue,Cheng Ru Group
Lin Xiao,Cheng Ru Group
He Fang,Cheng Ru Group
Li Bin,Marketing Department
Zhao Qing,Marketing Department
Qian Hua,Marketing Department
Feng Lei,Marketing Department
Tang Yi,Operations Department
Song Jie,Operations Department
Han Mei,Operations Department
Deng Kai,Operations Department
Peng Li,Finance Department
Cao Yan,Finance Department
Yuan Bo,Finance Department
Xiao Ran,Finance Department
"""

# Preset prizes in default lottery order:
# (name, quantity, avoid_groups, associated_drawer, level)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 8, [], "Chen Qixian", 3),
    ("Second Prize - Shopping Cards", 5, [], "Jin Duo", 2),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi", 1),
    ("Technology Department Exclusive Coupon", 3, ["Product Department"], "Chen Qixian", 4),
]
