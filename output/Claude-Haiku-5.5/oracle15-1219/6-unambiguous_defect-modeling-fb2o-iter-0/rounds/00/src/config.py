"""Global constants and menu option definitions."""

DEFAULT_PREVIEW_ROWS = 5
MAX_PREVIEW_ROWS = 1000
OUTPUT_DIR = "output"

IQR_MULTIPLIER = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0
DEFAULT_BIN_COUNT = 10
MAX_BIN_COUNT = 1000
TYPE_DETECTION_THRESHOLD = 0.95
SHEET_NAME_MAX_LENGTH = 31
DEFAULT_DECIMAL_PLACES = 2
MAX_DECIMAL_PLACES = 15

DELIMITER_CANDIDATES = (",", ";", " ", "\t")
DELIMITER_CHOICES = {
    "1": (",", "逗号 (,)"),
    "2": (";", "分号 (;)"),
    "3": (" ", "空格"),
    "4": ("\t", "制表符"),
}

QUOTING_MODES = ("none", "double", "single", "minimal")
QUOTING_CHOICES = {
    "1": ("none", "不加引号"),
    "2": ("double", "双引号 (\")"),
    "3": ("single", "单引号 (')"),
    "4": ("minimal", "按需加引号"),
}

NUMBER_FORMAT_CHOICES = {
    "1": ("decimal", "小数位数"),
    "2": ("percent", "百分比"),
    "3": ("scientific", "科学计数法"),
}

DATE_FORMAT_CHOICES = {
    "1": ("%Y-%m-%d", "ISO 8601 (YYYY-MM-DD)"),
    "2": ("%Y/%m/%d", "YYYY/MM/DD"),
    "3": ("%d/%m/%Y", "DD/MM/YYYY"),
    "4": ("%Y年%m月%d日", "中文日期 (YYYY年MM月DD日)"),
    "5": ("custom", "自定义格式"),
}

STRING_MODE_CHOICES = {
    "1": ("upper", "转大写"),
    "2": ("lower", "转小写"),
    "3": ("title", "首字母大写"),
    "4": ("strip", "去除首尾空格"),
    "5": ("remove_spaces", "去除所有空格"),
    "6": ("filter_special", "过滤特殊字符"),
}

MISSING_FILL_CHOICES = {
    "1": ("mean", "均值填充（数值型）"),
    "2": ("median", "中位数填充（数值型）"),
    "3": ("mode", "众数填充"),
    "4": ("zero", "填充为 0"),
    "5": ("ffill", "前向填充"),
    "6": ("bfill", "后向填充"),
    "7": ("constant", "自定义常量填充"),
}

OUTLIER_METHOD_CHOICES = {
    "1": ("iqr", "IQR 方法"),
    "2": ("zscore", "Z-score 方法"),
}

OUTLIER_MODE_CHOICES = {
    "1": ("mark", "标记异常值"),
    "2": ("replace", "替换为边界值"),
    "3": ("delete", "删除异常记录"),
}

BINNING_CHOICES = {
    "1": ("equal_width", "等宽分箱"),
    "2": ("equal_frequency", "等频分箱"),
}

CORRELATION_CHOICES = {
    "1": ("pearson", "Pearson"),
    "2": ("spearman", "Spearman"),
}

RESULT_FORMAT_CHOICES = {
    "1": ("xlsx", "Excel (.xlsx)"),
    "2": ("csv", "CSV (.csv)"),
}
