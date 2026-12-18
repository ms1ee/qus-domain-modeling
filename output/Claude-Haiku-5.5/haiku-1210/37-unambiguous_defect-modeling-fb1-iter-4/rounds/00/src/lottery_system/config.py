"""Built-in configuration: default participant list, preset prizes and rule constants."""

CHENG_RU_GROUP = "Cheng Ru Group"

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

LOTTERY_PERSONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

# Lottery persons whose consecutive draw results drive the Cheng Ru group protection.
PROTECTION_PRECEDING_PERSONS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is forcibly limited by the protection rule.
PROTECTED_PERSON = MA_JIAQI

# Built-in team building list. Format per line: Name,Department
DEFAULT_LIST_TEXT = """Zhang Wei,Technology Department
Li Na,Technology Department
Wang Qiang,Technology Department
Liu Yang,Technology Department
Li Bin,Technology Department
Chen Jie,Product Department
Zhao Min,Product Department
Sun Hao,Product Department
Zhou Ting,Product Department
Wu Lei,Product Department
Chen Qixian,Marketing Department
Xu Fang,Marketing Department
Hu Jun,Marketing Department
Guo Yan,Marketing Department
Jin Duo,Cheng Ru Group
Ma Jiaqi,Cheng Ru Group
Lin Mei,Cheng Ru Group
Gao Peng,Cheng Ru Group
He Qing,Cheng Ru Group
Luo Jing,Finance Department
Song Tao,Finance Department
Tang Xin,Finance Department
Han Bo,HR Department
Feng Lan,HR Department
Cao Yu,HR Department
"""

# Preset prizes, added in this order by default.
PRESET_PRIZES = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 10,
        "level": 3,
        "avoid_groups": [],
        "associated_drawer": CHEN_QIXIAN,
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 5,
        "level": 2,
        "avoid_groups": [],
        "associated_drawer": JIN_DUO,
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 2,
        "level": 1,
        "avoid_groups": [],
        "associated_drawer": MA_JIAQI,
    },
]
