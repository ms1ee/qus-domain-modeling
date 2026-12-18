"""命令行输入校验工具。所有错误提示均为中文。"""

import codecs
import math
import os

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class ValidationError(ValueError):
    """用户输入不合法时抛出，消息为面向用户的中文提示。"""


def read_input(prompt):
    """读取一行用户输入并去除首尾空白。"""
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n检测到输入结束，程序已退出。")


def parse_int(raw, min_value=None, max_value=None, name="输入值"):
    """解析整数并检查范围。"""
    text = str(raw).strip()
    try:
        value = int(text)
    except ValueError:
        raise ValidationError(f"{name}必须为整数，请重新输入。")
    if min_value is not None and value < min_value:
        raise ValidationError(f"{name}不能小于 {min_value}，请重新输入。")
    if max_value is not None and value > max_value:
        raise ValidationError(f"{name}不能大于 {max_value}，请重新输入。")
    return value


def parse_optional_int(raw, default, min_value=None, max_value=None, name="输入值"):
    """输入为空时返回默认值，否则解析整数。"""
    if str(raw).strip() == "":
        return default
    return parse_int(raw, min_value, max_value, name)


def parse_float(raw, name="输入值"):
    """解析有限浮点数。"""
    try:
        value = float(str(raw).strip())
    except ValueError:
        raise ValidationError(f"{name}必须为数字，请重新输入。")
    if not math.isfinite(value):
        raise ValidationError(f"{name}必须为有限数字，请重新输入。")
    return value


def parse_yes_no(raw, default=None):
    """解析是/否输入，支持 y/n、yes/no、是/否。"""
    text = str(raw).strip().lower()
    if text == "" and default is not None:
        return default
    if text in ("y", "yes", "是"):
        return True
    if text in ("n", "no", "否"):
        return False
    raise ValidationError("请输入 y(是) 或 n(否)。")


def validate_file_path(raw):
    """校验 Excel 文件路径。"""
    path = str(raw).strip().strip('"').strip("'")
    if not path:
        raise ValidationError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValidationError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValidationError("仅支持 .xlsx 或 .xls 格式文件。")
    return os.path.abspath(path)


def validate_json_file_path(raw):
    """校验 JSON 历史记录文件路径。"""
    path = str(raw).strip().strip('"').strip("'")
    if not path:
        raise ValidationError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValidationError(f"文件不存在：{path}")
    return os.path.abspath(path)


def validate_column(name, columns):
    """校验字段名称是否存在。"""
    cols = [str(c) for c in columns]
    if name not in cols:
        raise ValidationError(f"字段 '{name}' 不存在。可用字段：{'、'.join(cols)}")
    return name


def parse_column_list(raw, columns):
    """解析逗号分隔的字段名称列表，并校验每个字段存在。"""
    names = [item.strip() for item in str(raw).split(",") if item.strip()]
    if not names:
        raise ValidationError("请至少输入一个字段名称。")
    unique = []
    for name in names:
        validate_column(name, columns)
        if name not in unique:
            unique.append(name)
    return unique


def parse_mapping(raw):
    """解析枚举映射，格式为 原值=新值；原值=新值。"""
    text = str(raw).strip()
    if not text:
        raise ValidationError("映射关系不能为空，格式应为：原值=新值；原值=新值")
    mapping = {}
    for pair in text.split(";"):
        pair = pair.strip()
        if not pair:
            continue
        if "=" not in pair:
            raise ValidationError(f"映射项 '{pair}' 格式错误，应为 原值=新值。")
        key, value = pair.split("=", 1)
        key = key.strip()
        if not key:
            raise ValidationError("映射的原值不能为空。")
        if key in mapping:
            raise ValidationError(f"原值 '{key}' 重复定义，请修正。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValidationError("未解析到有效的映射关系。")
    return mapping


def validate_encoding(name):
    """校验编码名称是否受 Python 支持。"""
    try:
        codecs.lookup(name)
    except LookupError:
        raise ValidationError(f"不支持的编码：{name}")
    return name


def validate_positive_float(value, name="数值"):
    """校验正数。"""
    if value <= 0:
        raise ValidationError(f"{name}必须大于 0。")
    return value
