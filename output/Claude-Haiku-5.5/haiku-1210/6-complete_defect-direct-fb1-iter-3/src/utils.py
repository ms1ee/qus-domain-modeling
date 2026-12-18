"""通用工具函数：工作表名/文件名清洗、编号列表解析。"""
import re

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_SEPARATORS = re.compile(r"[,，\s]+")


def sanitize_sheet_name(name, existing=None):
    """将字段取值转换为合法的Excel工作表名（去除非法字符、限制31字符、避免重名）。"""
    taken = {str(item).lower() for item in (existing or [])}
    base = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    base = base[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    candidate = base
    counter = 1
    while candidate.lower() in taken:
        suffix = f"_{counter}"
        candidate = base[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_filename(name):
    """将任意文本转换为合法的文件名。"""
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return cleaned[:100] or "untitled"


def parse_index_list(raw, total):
    """解析编号输入（如 "1,3-4"、"all"），返回从0开始的索引列表。"""
    text = raw.strip().lower()
    if text in ("all", "全部", "*"):
        return list(range(total))
    if not text:
        raise ValueError("请输入至少一个编号")
    indexes = []
    for token in _SEPARATORS.split(text):
        if not token:
            continue
        if "-" in token:
            left, _, right = token.partition("-")
            if not (left.isdigit() and right.isdigit()):
                raise ValueError(f"无效的编号范围：{token}")
            start, end = int(left), int(right)
            if start > end:
                start, end = end, start
            numbers = list(range(start, end + 1))
        elif token.isdigit():
            numbers = [int(token)]
        else:
            raise ValueError(f"无效的编号：{token}")
        for number in numbers:
            if not 1 <= number <= total:
                raise ValueError(f"编号 {number} 超出范围（1-{total}）")
            if number - 1 not in indexes:
                indexes.append(number - 1)
    if not indexes:
        raise ValueError("未选择任何有效编号")
    return indexes
