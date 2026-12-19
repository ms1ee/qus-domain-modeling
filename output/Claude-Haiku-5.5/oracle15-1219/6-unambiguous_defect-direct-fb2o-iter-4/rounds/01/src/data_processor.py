"""数据处理模块：缺失值处理、行列转换与数据格式化。

为便于作为顶层模块直接导入，本模块不强制依赖包内相对导入。
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

try:  # 作为包的一部分导入时使用相对导入
    from .analysis import numeric_series
except ImportError:  # 作为顶层模块导入时回退到绝对导入
    from analysis import numeric_series  # type: ignore

DEFAULT_DECIMALS = 2
MAX_DECIMALS = 10
DEFAULT_DATE_FORMAT = "%Y-%m-%d"
SUPPORTED_EXCEL_SUFFIXES = (".xlsx", ".xls")

DELIMITER_CANDIDATES = [",", ";", "\t", " "]

STRING_OPS: dict[str, Callable[[str], str]] = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", s),
}

STRING_MODE_LABELS = {
    "upper": "转为大写",
    "lower": "转为小写",
    "title": "每个单词首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除全部空格",
    "filter_special": "过滤特殊字符",
}

QUOTE_MODES = ("none", "all", "non_numeric", "single")


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_value_stats(df: pd.DataFrame) -> dict:
    """缺失值统计：按字段与按记录两个维度。"""
    total_rows = int(len(df))
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": df.isna().sum().to_numpy().astype(int),
        "缺失比例": (df.isna().mean().to_numpy() if total_rows else np.zeros(df.shape[1])),
    })
    per_row = df.isna().sum(axis=1)
    records_with_missing = int((per_row > 0).sum())
    by_record = {
        "总记录数": total_rows,
        "含缺失值记录数": records_with_missing,
        "含缺失值记录比例": (records_with_missing / total_rows) if total_rows else 0.0,
        "每条记录缺失字段数分布": per_row.value_counts().sort_index(),
    }
    return {"by_field": by_field, "by_record": by_record}


def drop_missing(df: pd.DataFrame, how: str = "any") -> pd.DataFrame:
    """删除缺失记录。how=any：含任意缺失即删除；how=all：全部字段缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 any 或 all。")
    return df.dropna(how=how).reset_index(drop=True)


def drop_missing_columns(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """删除缺失比例超过阈值（0~1）的字段。"""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失比例阈值必须在 0 到 1 之间。")
    ratio = df.isna().mean()
    to_drop = ratio[ratio > threshold].index.tolist()
    return df.drop(columns=to_drop)


def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """填充指定字段的缺失值。

    method: mean（均值，数值型）、median（中位数，数值型）、mode（众数）、
            zero（补 0）、ffill（前向填充）、bfill（后向填充）、unknown（填充“未知”）。
    返回填充后的 DataFrame 副本。
    """
    _check_column(df, column)
    out = df.copy()
    name = str(method).strip().lower()
    series = out[column]
    if name in ("mean", "median"):
        values = numeric_series(out, column)
        fill_value = values.mean() if name == "mean" else values.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        out[column] = values.fillna(float(fill_value)).to_numpy()
    elif name == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        out[column] = series.fillna(modes.iloc[0])
    elif name == "zero":
        out[column] = series.fillna(0)
    elif name == "ffill":
        out[column] = series.ffill()
    elif name == "bfill":
        out[column] = series.bfill()
    elif name == "unknown":
        out[column] = series.fillna("未知")
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return out


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def rows_to_columns(df: pd.DataFrame, key_columns: list, value_column,
                    mode: str = "expand", connector: str = ", ",
                    prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合关键字段分组，将值字段展开为多列（expand）或用连接符合并为一列（join）。"""
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少指定一个聚合关键字段。")
    for col in keys + [value_column]:
        _check_column(df, col)
    if value_column in keys:
        raise ValueError("值字段不能与聚合关键字段相同。")
    if mode not in ("expand", "join"):
        raise ValueError("转换方式必须为 expand 或 join。")
    records: list[dict] = []
    for key, group in df.groupby(keys, dropna=False, sort=False):
        key_tuple = key if isinstance(key, tuple) else (key,)
        values = [f"{prefix}{v}{suffix}" for v in group[value_column].dropna().tolist()]
        record = dict(zip(keys, key_tuple))
        if mode == "join":
            record[value_column] = connector.join(values)
        else:
            for idx, v in enumerate(values, 1):
                record[f"{value_column}_{idx}"] = v
        records.append(record)
    if not records:
        return pd.DataFrame(columns=keys + [value_column])
    return pd.DataFrame(records)


def detect_delimiter(series: pd.Series) -> str | None:
    """自动识别常见分隔符（逗号、分号、Tab、空格），返回出现频率最高的分隔符。"""
    values = series.dropna().astype(str).head(500)
    if values.empty:
        return None
    best: str | None = None
    best_score = 0.0
    for delim in DELIMITER_CANDIDATES:
        score = float(values.str.contains(re.escape(delim), regex=True).mean())
        if score > best_score:
            best, best_score = delim, score
    return best


def _delimiter_pattern(delimiter: str) -> str:
    if delimiter == " ":
        return r"\s+"
    return r"\s*" + re.escape(delimiter) + r"\s*"


def split_column_to_rows(df: pd.DataFrame, column, delimiter: str | None = None) -> pd.DataFrame:
    """列转行：按分隔符将单元格拆分为多行，其他字段随之重复。delimiter 为空时自动识别。"""
    _check_column(df, column)
    delim = delimiter if delimiter else detect_delimiter(df[column])
    if not delim:
        raise ValueError("未能自动识别分隔符，请手动指定分隔符。")
    pattern = _delimiter_pattern(delim)

    def _split(value):
        if pd.isna(value):
            return [np.nan]
        parts = [p for p in re.split(pattern, str(value).strip()) if p != ""]
        return parts if parts else [np.nan]

    out = df.copy()
    out[column] = out[column].map(_split)
    return out.explode(column, ignore_index=True)


def _quote_text(text: str, is_numeric: bool, mode: str) -> str:
    if mode == "none":
        return text
    if mode == "all":
        return '"' + text.replace('"', '""') + '"'
    if mode == "non_numeric":
        if is_numeric:
            return text
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    raise ValueError(f"不支持的文本标记方式：{mode}")


def row_text_conversion(df: pd.DataFrame, columns: list, delimiter: str,
                        prefix: str = "", suffix: str = "", quote_mode: str = "none",
                        output_column: str = "文本") -> pd.DataFrame:
    """逐行文本化：每行的指定字段加前后缀、按标记方式加引号后，用分隔符拼接成一条文本。"""
    cols = list(columns)
    if not cols:
        raise ValueError("请至少选择一个参与文本化的字段。")
    for col in cols:
        _check_column(df, col)
    if not delimiter:
        raise ValueError("输出分隔符不能为空。")
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    lines: list[str] = []
    for row in df[cols].itertuples(index=False, name=None):
        items: list[str] = []
        for value in row:
            is_missing = pd.isna(value)
            text = "" if is_missing else f"{prefix}{value}{suffix}"
            is_num = (not is_missing) and isinstance(value, (int, float, np.integer, np.floating)) \
                and not isinstance(value, bool)
            items.append(_quote_text(text, is_num, quote_mode))
        lines.append(delimiter.join(items))
    return pd.DataFrame({output_column: lines})


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def replace_enum_values(df: pd.DataFrame, column, mapping: dict,
                        keep_unmatched: bool = True) -> pd.DataFrame:
    """枚举值替换：按映射表替换字段取值。"""
    _check_column(df, column)
    normalized = {str(k).strip(): v for k, v in mapping.items()}

    def _replace(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        if key in normalized:
            return normalized[key]
        return value if keep_unmatched else np.nan

    out = df.copy()
    out[column] = out[column].map(_replace)
    return out


def load_mapping(path: str | Path) -> dict:
    """读取映射表（.csv / .xlsx / .json）。表格文件首行为表头，前两列分别为原值与目标值。"""
    target = Path(path)
    if not target.is_file():
        raise ValueError(f"映射文件不存在：{target}")
    suffix = target.suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(target.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON 映射文件格式错误：{exc}") from exc
        if not isinstance(data, dict) or not data:
            raise ValueError("JSON 映射文件必须是非空的对象（键值对）。")
        return {str(k).strip(): v for k, v in data.items()}
    if suffix == ".csv":
        table = pd.read_csv(target, dtype=str, encoding="utf-8-sig")
    elif suffix in SUPPORTED_EXCEL_SUFFIXES:
        table = pd.read_excel(target, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx、.xls 或 .json 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、目标值。")
    mapping = {str(k).strip(): v for k, v in zip(table.iloc[:, 0], table.iloc[:, 1])
               if pd.notna(k)}
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def format_numeric(df: pd.DataFrame, column, decimals: int = DEFAULT_DECIMALS,
                   mode: str = "decimal") -> pd.DataFrame:
    """数值格式化。mode: decimal（保留小数）、percent（百分比）、scientific（科学计数法）。"""
    values = numeric_series(df, column)
    out = df.copy()
    if mode == "decimal":
        new = values.round(decimals).to_numpy()
    elif mode == "percent":
        new = values.map(lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%").to_numpy()
    elif mode == "scientific":
        new = values.map(lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}E}").to_numpy()
    else:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    out[column] = new
    return out


def standardize_dates(df: pd.DataFrame, column, fmt: str = DEFAULT_DATE_FORMAT) -> pd.DataFrame:
    """日期标准化：解析后按指定格式（如 %Y-%m-%d）输出字符串，无法解析的记为缺失。"""
    _check_column(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    out = df.copy()
    out[column] = parsed.dt.strftime(fmt)
    return out


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    """字符串处理：upper / lower / title / trim / remove_spaces / filter_special。"""
    _check_column(df, column)
    if mode not in STRING_OPS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    fn = STRING_OPS[mode]
    out = df.copy()
    out[column] = out[column].map(lambda v: v if pd.isna(v) else fn(str(v)))
    return out


def apply_format_rules(df: pd.DataFrame, rules: list[dict]) -> pd.DataFrame:
    """依次应用格式化规则。规则类型：enum / numeric / date / string。"""
    out = df.copy()
    for rule in rules:
        kind = rule.get("type")
        column = rule.get("column")
        if kind == "enum":
            out = replace_enum_values(out, column, rule["mapping"], rule.get("keep_unmatched", True))
        elif kind == "numeric":
            out = format_numeric(out, column, rule.get("decimals", DEFAULT_DECIMALS),
                                 rule.get("mode", "decimal"))
        elif kind == "date":
            out = standardize_dates(out, column, rule.get("fmt", DEFAULT_DATE_FORMAT))
        elif kind == "string":
            out = process_strings(out, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return out


def describe_rule(rule: dict) -> str:
    """生成格式化规则的可读描述。"""
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "enum":
        keep = "保留未匹配值" if rule.get("keep_unmatched", True) else "未匹配值置空"
        return f"枚举替换 [{column}]：映射 {len(rule['mapping'])} 项，{keep}"
    if kind == "numeric":
        mode_names = {"decimal": "普通小数", "percent": "百分比", "scientific": "科学计数法"}
        return (f"数值格式化 [{column}]：{mode_names.get(rule.get('mode'), rule.get('mode'))}，"
                f"小数位 {rule.get('decimals')}")
    if kind == "date":
        return f"日期标准化 [{column}]：格式 {rule.get('fmt')}"
    if kind == "string":
        return f"字符串处理 [{column}]：{STRING_MODE_LABELS.get(rule.get('mode'), rule.get('mode'))}"
    return f"未知规则：{rule}"
