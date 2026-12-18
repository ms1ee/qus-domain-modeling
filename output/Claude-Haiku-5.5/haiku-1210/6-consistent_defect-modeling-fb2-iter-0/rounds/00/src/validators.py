"""输入校验工具：统一的交互式输入、参数校验与导航命令处理。"""
import math
import re


class ValidationError(Exception):
    """用户输入或操作参数校验失败时抛出，message 为中文提示信息。"""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class NavigationRequest(Exception):
    """用户请求直接切换功能时抛出：target 为 "main" 或 "1"~"6"。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(prompt):
    """读取一行输入，处理全局导航命令：q 返回主菜单，g1~g6 直接切换功能。"""
    text = input(prompt).strip()
    if text.lower() == "q":
        raise NavigationRequest("main")
    match = re.fullmatch(r"[gG]([1-6])", text)
    if match:
        raise NavigationRequest(match.group(1))
    return text


def ask_with(prompt, parser):
    """反复读取输入，直到 parser 校验通过；校验失败时打印中文提示并重试。"""
    while True:
        text = read_input(prompt)
        try:
            return parser(text)
        except ValidationError as exc:
            print(f"输入错误：{exc.message}")


def ask_text(prompt, allow_empty=False, default=None):
    """读取文本输入。"""

    def parser(text):
        if not text:
            if default is not None:
                return default
            if allow_empty:
                return ""
            raise ValidationError("输入不能为空，请重新输入。")
        return text

    return ask_with(prompt, parser)


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """读取整数输入，可限定范围；输入为空且提供 default 时返回默认值。"""

    def parser(text):
        if not text and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            raise ValidationError("请输入有效的整数。")
        if min_value is not None and value < min_value:
            raise ValidationError(f"输入值不能小于 {min_value}。")
        if max_value is not None and value > max_value:
            raise ValidationError(f"输入值不能大于 {max_value}。")
        return value

    return ask_with(prompt, parser)


def ask_float(prompt, min_value=None, max_value=None):
    """读取浮点数输入，可限定范围。"""

    def parser(text):
        try:
            value = float(text)
        except ValueError:
            raise ValidationError("请输入有效的数值。")
        if not math.isfinite(value):
            raise ValidationError("数值必须是有限的数字。")
        if min_value is not None and value < min_value:
            raise ValidationError(f"数值不能小于 {min_value}。")
        if max_value is not None and value > max_value:
            raise ValidationError(f"数值不能大于 {max_value}。")
        return value

    return ask_with(prompt, parser)


def print_numbered(options):
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")


def ask_choice(prompt, options):
    """单选：打印编号选项，返回所选项的 0 起始下标。"""
    if not options:
        raise ValidationError("没有可供选择的选项。")
    print_numbered(options)

    def parser(text):
        if not text.isdigit():
            raise ValidationError("请输入选项编号。")
        number = int(text)
        if not 1 <= number <= len(options):
            raise ValidationError(f"请输入 1 到 {len(options)} 之间的编号。")
        return number - 1

    return ask_with(prompt, parser)


def ask_multi_choice(prompt, options):
    """多选：输入以逗号或空白分隔的编号，返回 0 起始下标列表（去重、保持输入顺序）。"""
    if not options:
        raise ValidationError("没有可供选择的选项。")
    print_numbered(options)

    def parser(text):
        parts = [p for p in re.split(r"[,，\s]+", text) if p]
        if not parts:
            raise ValidationError("请至少选择一个选项。")
        result = []
        for part in parts:
            if not part.isdigit():
                raise ValidationError(f"“{part}”不是有效的选项编号。")
            number = int(part)
            if not 1 <= number <= len(options):
                raise ValidationError(f"编号 {number} 超出范围（1 到 {len(options)}）。")
            if number - 1 not in result:
                result.append(number - 1)
        return result

    return ask_with(prompt, parser)


def ask_yes_no(prompt, default=False):
    """读取是/否输入：y/yes/是 为真，n/no/否 为假，空输入使用默认值。"""
    hint = "[Y/n]" if default else "[y/N]"

    def parser(text):
        if not text:
            return default
        lowered = text.lower()
        if lowered in ("y", "yes", "是"):
            return True
        if lowered in ("n", "no", "否"):
            return False
        raise ValidationError("请输入 y（是）或 n（否）。")

    return ask_with(f"{prompt} {hint} ", parser)


def parse_mapping(text):
    """解析枚举映射，格式为 原值=新值，多组以逗号分隔。"""
    mapping = {}
    for item in text.replace("，", ",").split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValidationError(f"映射项“{item}”格式错误，应为 原值=新值。")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValidationError(f"映射项“{item}”的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValidationError("映射不能为空，请按 原值=新值 的格式输入。")
    return mapping


def ask_mapping(prompt):
    return ask_with(prompt, parse_mapping)
