"""Interactive input validation helpers. All error prompts are in Chinese."""

import codecs
import math
import os
from typing import Dict, List, Optional, Sequence


def prompt_text(message: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    """Prompt for a non-empty text value (or an empty string when allowed)."""
    while True:
        value = input(message).strip()
        if value:
            return value
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def prompt_int(message: str, min_value: Optional[int] = None,
               max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    """Prompt for an integer within an optional range."""
    while True:
        raw = input(message).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
        elif max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
        else:
            return value


def prompt_float(message: str, min_value: Optional[float] = None,
                 max_value: Optional[float] = None, default: Optional[float] = None) -> float:
    """Prompt for a finite floating point number within an optional range."""
    while True:
        raw = input(message).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：数值必须为有限数字。")
        elif min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
        elif max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
        else:
            return value


def prompt_yes_no(message: str) -> bool:
    """Prompt for a yes/no answer."""
    while True:
        raw = input(f"{message} (y/n): ").strip().lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def prompt_option(message: str, options: Dict[str, str]) -> str:
    """Show numbered options and return the chosen key."""
    print(message)
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = input("请选择编号: ").strip()
        if raw in options:
            return raw
        print("输入无效：请输入菜单中列出的编号。")


def prompt_file_path(message: str, extensions: Sequence[str]) -> str:
    """Prompt for an existing file with one of the given extensions."""
    while True:
        raw = input(message).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in [e.lower() for e in extensions]:
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return raw


def prompt_output_path(message: str, default_path: str, extension: str = "") -> str:
    """Prompt for an output file path; creates the parent directory if needed."""
    while True:
        raw = input(message).strip().strip('"').strip("'")
        if not raw:
            raw = default_path
        if extension and not raw.lower().endswith(extension.lower()):
            raw += extension
        directory = os.path.dirname(os.path.abspath(raw))
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            print(f"输入无效：无法创建目录（{exc}），请重新输入。")
            continue
        return raw


def prompt_encoding(message: str, default: str) -> str:
    """Prompt for a text encoding name that Python supports."""
    while True:
        raw = input(message).strip() or default
        try:
            codecs.lookup(raw)
            return raw
        except LookupError:
            print("输入无效：不支持的编码格式，请重新输入。")


def prompt_mapping(message: str) -> Dict[str, str]:
    """Prompt for key=value pairs separated by semicolons."""
    while True:
        raw = input(message).strip()
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        mapping: Dict[str, str] = {}
        error = None
        for pair in raw.split(";"):
            pair = pair.strip()
            if not pair:
                continue
            if "=" not in pair:
                error = f"映射项 '{pair}' 格式错误，应为 原值=新值。"
                break
            key, value = pair.split("=", 1)
            key = key.strip()
            if not key:
                error = "原值不能为空。"
                break
            if key in mapping:
                error = f"原值 '{key}' 重复定义。"
                break
            mapping[key] = value.strip()
        if error:
            print(f"输入无效：{error}")
            continue
        if not mapping:
            print("映射规则不能为空，请重新输入。")
            continue
        return mapping


def _print_items(items: Sequence[str]) -> None:
    for index, item in enumerate(items, start=1):
        print(f"  {index}. {item}")


def _resolve(token: str, items: Sequence[str]) -> Optional[str]:
    token = token.strip()
    if token in items:
        return token
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(items):
            return items[index - 1]
    return None


def prompt_select(items: Sequence[str], message: str) -> str:
    """Select one item by name or 1-based index."""
    items = [str(item) for item in items]
    if not items:
        raise ValueError("没有可选的项目。")
    _print_items(items)
    while True:
        raw = input(message).strip()
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        name = _resolve(raw, items)
        if name is not None:
            return name
        print("输入无效：请输入列表中的名称或编号。")


def prompt_multi_select(items: Sequence[str], message: str, allow_all: bool = False) -> List[str]:
    """Select several items by name or index (comma separated); '*' selects all when allowed."""
    items = [str(item) for item in items]
    if not items:
        raise ValueError("没有可选的项目。")
    _print_items(items)
    while True:
        raw = input(message).strip()
        if allow_all and raw == "*":
            return list(items)
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        tokens = [t for t in raw.replace("，", ",").split(",") if t.strip()]
        selected: List[str] = []
        valid = True
        for token in tokens:
            name = _resolve(token, items)
            if name is None:
                print(f"输入无效：'{token.strip()}' 不在可选列表中。")
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid and selected:
            return selected
        if valid:
            print("输入不能为空，请重新输入。")
