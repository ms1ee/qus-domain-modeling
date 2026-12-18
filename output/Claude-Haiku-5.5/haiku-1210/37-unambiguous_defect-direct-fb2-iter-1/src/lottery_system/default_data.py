"""Built-in default data for the lottery system."""

# Format of every participant line: Name,Department
# Lines starting with '#' and blank lines are ignored.
DEFAULT_USER_LIST_TEXT = """\
# Name,Department
Zhang Wei,Technology Department
Liu Yang,Technology Department
Wang Hao,Technology Department
Sun Lei,Technology Department
Li Bin,Product Department
Zhao Min,Product Department
Zhou Jing,Product Department
Wu Tao,Product Department
Ma Jiaqi,Cheng Ru Group
Xu Ning,Cheng Ru Group
Hu Chen,Cheng Ru Group
Gao Yuan,Cheng Ru Group
Jin Duo,Marketing Department
Lin Xia,Marketing Department
He Fei,Marketing Department
Guo Qiang,Marketing Department
Chen Qixian,Operations Department
Luo Mei,Operations Department
Song Bo,Operations Department
Tang Jie,Operations Department
Han Ying,Human Resources Department
Feng Yu,Human Resources Department
Deng Hui,Human Resources Department
Cao Ming,Human Resources Department
"""

# Each entry: (prize name, quantity, avoid groups, associated lottery person)
DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 6, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 4, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]
