"""Input validation helpers. All prompts and error messages are in Chinese."""

import codecs
import math
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

CANCEL_TOKEN = "/q"
YES_TOKENS = {"y", "yes", "是"}
NO_TOKENS = {"n", "no", "否"}


@dataclass
class ValidationMessage:
    language: str
    text: str
    isValid: bool


class InputAborted(Exception):
    """Raised when the user types the cancel token to abandon the current operation."""


def build_message(is_valid: bool, text: str) -> ValidationMessage:
    return ValidationMessage(language="zh-CN", text=text, isValid=is_valid)


def print_error(text: str) -> None:
    print(build_message(False, f"[错误] {text}").text)


def print_info(text: str) -> None:
    print(build_message(True, f"[提示] {text}").text)


def read_raw(prompt: str) -> str:
    raw = input(prompt).rstrip("\r\n")
    if raw.strip() == CANCEL_TOKEN:
        raise InputAborted()
    return raw


def ask(prompt: str) -> str:
    return read_raw(prompt).strip()


def ask_choice(prompt: str, options: Dict[str, str]) -> str:
    """Return the key of the selected option (keys are validated)."""
    while True:
        raw = ask(prompt)
        if raw in options:
            return raw
        print_error(f"无效选项 '{raw}'，可选值: {', '.join(options.keys())}")


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None, strict: bool = False) -> float:
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if math.isnan(value) or math.isinf(value):
            print_error("数值无效，请重新输入。")
            continue
        if min_value is not None:
            if (strict and value <= min_value) or (not strict and value < min_value):
                bound = "大于" if strict else "不小于"
                print_error(f"输入值必须{bound} {min_value}。")
                continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        raw = ask(prompt).lower()
        if raw == "":
            return default
        if raw in YES_TOKENS:
            return True
        if raw in NO_TOKENS:
            return False
        print_error("请输入 y 或 n。")


def ask_text(prompt: str, allow_empty: bool = False, default: str = "") -> str:
    """Read free text. Whitespace is preserved (useful for connectors/prefixes)."""
    while True:
        raw = read_raw(prompt)
        if raw == "":
            if allow_empty:
                return default
            print_error("输入不能为空。")
            continue
        if not allow_empty and raw.strip() == "":
            print_error("输入不能全部为空白字符。")
            continue
        return raw


def _resolve_column(token: str, options: Sequence[str]) -> Optional[str]:
    if token in options:
        return token
    if token.isdigit() and 1 <= int(token) <= len(options):
        return options[int(token) - 1]
    return None


def ask_column(prompt: str, options: Sequence[str]) -> str:
    if not options:
        raise ValueError("没有可选字段。")
    while True:
        raw = ask(prompt)
        resolved = _resolve_column(raw, options)
        if resolved is not None:
            return resolved
        print_error(f"字段 '{raw}' 不存在或不可用。可输入字段名或序号(1-{len(options)})。")


def ask_columns(prompt: str, options: Sequence[str]) -> List[str]:
    if not options:
        raise ValueError("没有可选字段。")
    while True:
        raw = ask(prompt)
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print_error("请至少选择一个字段。")
            continue
        result: List[str] = []
        valid = True
        for part in parts:
            resolved = _resolve_column(part, options)
            if resolved is None:
                print_error(f"字段 '{part}' 不存在或不可用。")
                valid = False
                break
            if resolved not in result:
                result.append(resolved)
        if valid:
            return result


def ask_file_path(prompt: str, extensions: Sequence[str] = (".xlsx", ".xls")) -> str:
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not raw:
            print_error("路径不能为空。")
            continue
        if not os.path.isfile(raw):
            print_error("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print_error(f"文件格式不支持，仅支持: {', '.join(extensions)}")
            continue
        return raw


def ask_directory(prompt: str, default: str) -> str:
    while True:
        raw = ask(prompt) or default
        if os.path.exists(raw) and not os.path.isdir(raw):
            print_error("该路径已存在且不是目录，请重新输入。")
            continue
        return raw


def ask_encoding(prompt: str, default: str = "utf-8-sig") -> str:
    while True:
        raw = ask(prompt) or default
        try:
            codecs.lookup(raw)
            return raw
        except LookupError:
            print_error(f"不支持的编码: {raw}")


def ask_mapping(prompt: str) -> Dict[str, str]:
    """Parse interactive mapping input of the form key=value;key2=value2."""
    while True:
        raw = ask(prompt)
        mapping: Dict[str, str] = {}
        error: Optional[str] = None
        for part in raw.split(";"):
            part = part.strip()
            if not part:
                continue
            if "=" not in part:
                error = f"映射项 '{part}' 缺少 '='，格式应为 key=value。"
                break
            key, value = part.split("=", 1)
            key, value = key.strip(), value.strip()
            if not key:
                error = "映射的原值不能为空。"
                break
            mapping[key] = value
        if error:
            print_error(error)
            continue
        if not mapping:
            print_error("映射规则不能为空，格式应为 key=value。")
            continue
        return mapping
