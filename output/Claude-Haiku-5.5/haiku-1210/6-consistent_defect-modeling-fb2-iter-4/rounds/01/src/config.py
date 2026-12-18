"""Global configuration constants and option tables."""

import os

DEFAULT_PREVIEW_ROWS = 10
CATEGORICAL_MAX_DISTINCT = 10
OUTPUT_DIR = "outputs"
CSV_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "csv")
HISTORY_FILE_NAME = "history.json"
MAX_HISTORY_ENTRIES = 100
SUPPORTED_EXCEL_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_CSV_ENCODING = "utf-8-sig"

# Option tables: key -> (internal value, Chinese label)
ISO_DATE_OPTIONS = {
    "1": ("%Y-%m-%d", "ISO 8601 日期（YYYY-MM-DD）"),
    "2": ("%Y-%m-%dT%H:%M:%S", "ISO 8601 日期时间（YYYY-MM-DDTHH:MM:SS）"),
}
NUMERIC_FORMAT_OPTIONS = {
    "1": ("decimal", "小数位格式"),
    "2": ("percent", "百分比"),
    "3": ("scientific", "科学计数法"),
}
STRING_CASE_OPTIONS = {
    "1": ("none", "不转换"),
    "2": ("upper", "转大写"),
    "3": ("lower", "转小写"),
    "4": ("title", "首字母大写"),
}
MISSING_FILL_OPTIONS = {
    "1": ("mean", "均值填充"),
    "2": ("median", "中位数填充"),
    "3": ("mode", "众数填充"),
    "4": ("custom", "自定义值填充"),
}
DELIMITER_OPTIONS = {
    "1": (",", "逗号 ,"),
    "2": (";", "分号 ;"),
    "3": ("\t", "制表符"),
    "4": (" ", "空格"),
    "5": ("|", "竖线 |"),
}
TEXT_MARK_OPTIONS = {
    "1": ("none", "不加引号"),
    "2": ("single", "单引号 '"),
    "3": ("double", '双引号 "'),
}
