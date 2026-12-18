"""Chinese user-facing validation messages."""

from dataclasses import dataclass


@dataclass
class ValidationMessage:
    language: str
    text: str


MESSAGES = {
    "no_data": ValidationMessage("zh-CN", "请先在“数据导入”中导入Excel数据。"),
    "invalid_option": ValidationMessage("zh-CN", "选项无效，请输入列表中的编号。"),
    "invalid_number": ValidationMessage("zh-CN", "请输入有效的数字。"),
    "invalid_column": ValidationMessage("zh-CN", "字段不存在，请重新输入。"),
    "file_not_found": ValidationMessage("zh-CN", "文件不存在，请检查路径后重新输入。"),
    "bad_extension": ValidationMessage("zh-CN", "文件格式不支持，请使用 .xlsx 或 .xls 文件。"),
}


def get_message(key: str) -> str:
    return MESSAGES[key].text
