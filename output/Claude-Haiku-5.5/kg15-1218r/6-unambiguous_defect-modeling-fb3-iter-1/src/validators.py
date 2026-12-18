"""Input validation helpers. Every user-facing error message is written in Chinese."""
import math
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional


@dataclass
class ValidationResult:
    isValid: bool
    chinesePrompt: str = ""
    value: Any = None


def _ok(value: Any) -> ValidationResult:
    return ValidationResult(True, "", value)


def _fail(message: str) -> ValidationResult:
    return ValidationResult(False, message, None)


def validate_text(text, allow_empty=False, default=None) -> ValidationResult:
    s = (text or "").strip()
    if not s:
        if default is not None:
            return _ok(default)
        if allow_empty:
            return _ok("")
        return _fail("输入不能为空，请重新输入。")
    return _ok(s)


def validate_int(text, low=None, high=None, default=None) -> ValidationResult:
    s = (text or "").strip()
    if not s and default is not None:
        return _ok(int(default))
    try:
        value = int(s)
    except ValueError:
        return _fail("请输入有效的整数。")
    if (low is not None and value < low) or (high is not None and value > high):
        return _fail(f"输入值超出范围，应在 {low} 到 {high} 之间。")
    return _ok(value)


def validate_float(text, low=None, high=None, default=None) -> ValidationResult:
    s = (text or "").strip()
    if not s and default is not None:
        return _ok(float(default))
    try:
        value = float(s)
    except ValueError:
        return _fail("请输入有效的数字。")
    if not math.isfinite(value):
        return _fail("请输入有限的数字。")
    if (low is not None and value < low) or (high is not None and value > high):
        return _fail(f"输入值超出范围，应在 {low} 到 {high} 之间。")
    return _ok(value)


def validate_choice(text, choices, default=None) -> ValidationResult:
    s = (text or "").strip()
    if not s and default is not None:
        return _ok(default)
    for choice in choices:
        if s.lower() == str(choice).lower():
            return _ok(choice)
    options = "、".join(str(c) for c in choices)
    return _fail(f"无效选项，可选值为：{options}。")


def validate_yes_no(text, default=None) -> ValidationResult:
    s = (text or "").strip().lower()
    if not s:
        if default is None:
            return _fail("请输入 y（是）或 n（否）。")
        return _ok(bool(default))
    if s in ("y", "yes", "是"):
        return _ok(True)
    if s in ("n", "no", "否"):
        return _ok(False)
    return _fail("请输入 y（是）或 n（否）。")


def validate_file_path(text, extensions) -> ValidationResult:
    s = (text or "").strip().strip('"').strip("'")
    if not s:
        return _fail("文件路径不能为空。")
    if not os.path.isfile(s):
        return _fail("文件不存在，请检查路径后重新输入。")
    if os.path.splitext(s)[1].lower() not in extensions:
        return _fail(f"文件格式不支持，仅支持：{'、'.join(extensions)}。")
    return _ok(os.path.abspath(s))


def validate_output_dir(text, default: Optional[str] = None) -> ValidationResult:
    s = (text or "").strip() or (default or "")
    if not s:
        return _fail("输出目录不能为空。")
    try:
        os.makedirs(s, exist_ok=True)
    except OSError as exc:
        return _fail(f"无法创建或访问输出目录：{exc}")
    return _ok(os.path.abspath(s))


def validate_column(text, columns) -> ValidationResult:
    s = (text or "").strip()
    if not s:
        return _fail("字段名不能为空，请重新输入。")
    names = [str(c) for c in columns]
    if s in names:
        return _ok(columns[names.index(s)])
    if s.isdigit() and 1 <= int(s) <= len(columns):
        return _ok(columns[int(s) - 1])
    return _fail(f"字段 '{s}' 不存在。可选字段：{'、'.join(names)}")


def validate_column_list(text, columns) -> ValidationResult:
    parts = [p.strip() for p in (text or "").replace("，", ",").split(",") if p.strip()]
    if not parts:
        return _fail("请至少输入一个字段名。")
    result = []
    for part in parts:
        res = validate_column(part, columns)
        if not res.isValid:
            return res
        if res.value not in result:
            result.append(res.value)
    return _ok(result)


def validate_sheet_selection(text, sheet_names) -> ValidationResult:
    s = (text or "").strip()
    names = list(sheet_names)
    if not names:
        return _fail("当前文件没有可用工作表。")
    if not s:
        return _ok([names[0]])
    if s.lower() in ("all", "全部"):
        return _ok(names)
    selected = []
    for part in s.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if part.isdigit():
            idx = int(part)
            if not 1 <= idx <= len(names):
                return _fail(f"工作表编号 {idx} 超出范围（1-{len(names)}）。")
            name = names[idx - 1]
        elif part in names:
            name = part
        else:
            return _fail(f"工作表 '{part}' 不存在。")
        if name not in selected:
            selected.append(name)
    if not selected:
        return _fail("请至少选择一个工作表。")
    return _ok(selected)


def validate_date_format(text) -> ValidationResult:
    s = (text or "").strip()
    if not s or s.lower() == "iso":
        return _ok("iso")
    if "%" not in s:
        return _fail("自定义日期格式需包含 strftime 占位符，例如 %Y-%m-%d。")
    try:
        datetime(2000, 1, 2, 3, 4, 5).strftime(s)
    except ValueError:
        return _fail("日期格式无效，请检查 strftime 占位符。")
    return _ok(s)
