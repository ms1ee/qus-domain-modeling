"""Built-in default data: team building participant list and preset prizes."""

DEFAULT_PARTICIPANTS_TEXT = """\
# Built-in team building list. Format per line: Name,Department
Chen Qixian,Technology Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Fang,Technology Department
Li Na,Technology Department
Chen Hao,Technology Department
Jin Duo,Product Department
Zhao Min,Product Department
Sun Jie,Product Department
Zhou Lei,Product Department
Wu Qiang,Product Department
Qian Ying,Product Department
Xu Tao,Cheng Ru Group
He Jing,Cheng Ru Group
Gao Peng,Cheng Ru Group
Lin Xia,Cheng Ru Group
Ye Ting,Cheng Ru Group
Ma Jiaqi,Marketing Department
Huang Yu,Marketing Department
Zhu Hua,Marketing Department
Guo Ming,Marketing Department
Ma Li,Marketing Department
Luo Bo,Marketing Department
Li Bin,Operations Department
Tang Ping,Operations Department
Song Yan,Operations Department
Deng Hui,Operations Department
Feng Chao,Operations Department
Han Mei,Operations Department
"""

# Each preset: (name, quantity, avoid_groups, associated lottery person)
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 10, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]
