"""Built-in default team building list and preset prize library."""

from lottery_system.models import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI

TECHNOLOGY_DEPT = "Technology Department"
PRODUCT_DEPT = "Product Department"
MARKETING_DEPT = "Marketing Department"
HR_DEPT = "Human Resources Department"
FINANCE_DEPT = "Finance Department"

# (name, department)
DEFAULT_USERS: list[tuple[str, str]] = [
    ("Zhang San", TECHNOLOGY_DEPT),
    (LI_BIN, TECHNOLOGY_DEPT),
    ("Wang Hao", TECHNOLOGY_DEPT),
    ("Wang Wu", PRODUCT_DEPT),
    ("Zhao Liu", PRODUCT_DEPT),
    ("Qian Ba", PRODUCT_DEPT),
    (CHEN_QIXIAN, MARKETING_DEPT),
    ("Zhou Jun", MARKETING_DEPT),
    ("Wu Ping", MARKETING_DEPT),
    (JIN_DUO, HR_DEPT),
    ("Sun Hui", HR_DEPT),
    (MA_JIAQI, FINANCE_DEPT),
    ("Zheng Yi", FINANCE_DEPT),
    ("Xu Ran", CHENG_RU_GROUP),
    ("Gao Yang", CHENG_RU_GROUP),
    ("Lin Xiao", CHENG_RU_GROUP),
    ("Sun Mei", CHENG_RU_GROUP),
]

# (name, level, quantity, associated lottery person); level 1 is the highest prize
DEFAULT_PRIZES: list[tuple[str, int, int, str]] = [
    ("Third Prize - Movie Tickets", 3, 6, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 2, 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, 1, MA_JIAQI),
]
