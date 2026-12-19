"""Built-in default team building participant list and preset prizes."""

from lottery_system.config import CHEN_QIXIAN, JIN_DUO, MA_JIAQI

# Format: Name,Department (one participant per line)
DEFAULT_LIST_TEXT = """\
Chen Qixian,Technology Department
Jin Duo,Product Department
Ma Jiaqi,Cheng Ru Group
Li Bin,Operations Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Fang,Product Department
Zhao Lei,Product Department
Sun Hao,Marketing Department
Zhou Min,Marketing Department
Wu Tao,Finance Department
Zheng Ling,Finance Department
Feng Jun,HR Department
Chen Xi,HR Department
Xu Ning,Operations Department
Hu Qiang,Operations Department
Guo Yan,Cheng Ru Group
He Jing,Cheng Ru Group
Gao Peng,Cheng Ru Group
Lin Xiao,Cheng Ru Group
Luo Mei,Administration Department
Song Bo,Administration Department
Tang Yue,Customer Service Department
Han Bing,Customer Service Department
Deng Hui,Customer Service Department
Cao Rui,Technology Department
Peng Lan,Product Department
Yuan Kai,Marketing Department
Xiao Ming,Finance Department
Du Jie,Operations Department
"""

# (name, quantity, avoid_groups, associated_drawer), in default addition order
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]
