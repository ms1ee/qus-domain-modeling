"""Built-in default participant list and preset prizes."""

DEFAULT_PARTICIPANTS_TEXT = """\
# Built-in team building participant list
# Format per line: Name,Department
# Lines starting with '#' and blank lines are ignored.
Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Operations Department
Li Bin,Marketing Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Fang,Technology Department
Zhao Min,Product Department
Sun Lei,Cheng Ru Group
Zhou Yun,Cheng Ru Group
Wu Hao,Cheng Ru Group
Xu Ting,Cheng Ru Group
Hu Jun,Product Department
Guo Jing,Product Department
He Qiang,Product Department
Gao Lin,Marketing Department
Lin Xia,Marketing Department
Luo Tao,Marketing Department
Song Ye,Finance Department
Tang Hui,Finance Department
Han Bo,Finance Department
Feng Yu,Human Resources Department
Deng Mei,Human Resources Department
Cao Kai,Human Resources Department
Peng Lu,Operations Department
Xiao Rui,Operations Department
Yuan Chao,Operations Department
Su Ning,Technology Department
Lu Jie,Finance Department
Ding Ning,Marketing Department
"""

# (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 4, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]
