"""数据格式操作、格式化规则与缺失值处理模块。"""
from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import pandas as pd

AUTO_DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
QUOTE_MODES = ("none", "double", "single", "auto")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
ISO_DATE_FORMAT = "%Y-%m-%d"

FIELD_NUMERIC = "数值型"
FIELD_DATE = "日期型"
FIELD_CATEGORICAL = "分类型"

_SPECIAL_CHAR_RE = re.compile(r"[^\w\u4e00-\u9fff]")


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def classify_field_type(series: pd.Series) -> str:
    """判断字段类型：数值型 / 日期型 / 分类型。"""
    if pd.api.types.is_bool_dtype(series):
        return FIELD_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return FIELD_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return FIELD_DATE
    non_null = series.dropna()
    if non_null.empty:
        return FIELD_CATEGORICAL
    sample = non_null.head(50).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    ratio = float(parsed.notna().mean())
    return FIELD_DATE if ratio >= 0.8 else FIELD_CATEGORICAL


# ---------------------------------------------------------------------------
# 缺失值统计、删除与填充
# ---------------------------------------------------------------------------
def compute_missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """按字段统计缺失数与缺失率。"""
    total = len(df)
    missing = df.isna().sum()
    rate = missing / total if total else missing * 0.0
    return pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": missing.values.astype(int),
        "缺失率": rate.values.astype(float),
    })


def compute_missing_by_record(df: pd.DataFrame) -> dict:
    """按记录统计缺失情况。"""
    per_row = df.isna().sum(axis=1)
    return {
        "记录总数": int(len(df)),
        "含缺失记录数": int((per_row > 0).sum()),
        "缺失字段数分布": per_row.value_counts().sort_index(),
    }


def delete_missing_values(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时检查所有字段。"""
    subset = None
    if columns:
        for col in columns:
            _ensure_column(df, col)
        subset = list(columns)
    return df.dropna(subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """填充指定字段的缺失值。

    method 可为：mean（均值）、median（中位数）、mode（众数）、zero（0）、
    ffill（前向填充）、bfill（后向填充）；其他文本视为自定义常量。
    返回填充后的 DataFrame 副本。
    """
    _ensure_column(df, column)
    method_text = str(method).strip()
    if method_text == "":
        raise ValueError("填充方法不能为空")

    result = df.copy()
    series = result[column]
    numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)

    if method_text == "mean":
        if not numeric:
            raise ValueError("均值填充仅适用于数值字段")
        result[column] = series.fillna(series.mean())
    elif method_text == "median":
        if not numeric:
            raise ValueError("中位数填充仅适用于数值字段")
        result[column] = series.fillna(series.median())
    elif method_text == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段不存在可用的众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method_text == "zero":
        if not numeric:
            raise ValueError("零值填充仅适用于数值字段")
        result[column] = series.fillna(0)
    elif method_text == "ffill":
        result[column] = series.ffill()
    elif method_text == "bfill":
        result[column] = series.bfill()
    else:
        if numeric:
            try:
                fill_value = float(method_text)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须为数字") from exc
        else:
            fill_value = method_text
        result[column] = series.fillna(fill_value)
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------
def row_to_column(df: pd.DataFrame, aggregation_key: str, value_column: str,
                  connector: str = "_", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合关键字段分组，将值字段按出现顺序展开为多列。"""
    _ensure_column(df, aggregation_key)
    _ensure_column(df, value_column)
    if aggregation_key == value_column:
        raise ValueError("聚合关键字段与值字段不能相同")
    if df.empty:
        raise ValueError("数据为空，无法执行行转列")

    work = df[[aggregation_key, value_column]].dropna(subset=[aggregation_key]).copy()
    if work.empty:
        raise ValueError("聚合关键字段全部为空，无法执行行转列")
    work["_序号"] = work.groupby(aggregation_key).cumcount() + 1
    work["_值"] = work[value_column].map(
        lambda v: "" if pd.isna(v) else f"{prefix}{v}{suffix}"
    )
    wide = work.pivot(index=aggregation_key, columns="_序号", values="_值")
    wide.columns = [f"{value_column}{connector}{int(c)}" for c in wide.columns]
    wide = wide.fillna("").reset_index()
    return wide


def detect_delimiter(series: pd.Series) -> str:
    """自动识别常见分隔符（逗号/分号/Tab/空格）。非空格分隔符优先。"""
    counts = {d: 0 for d in AUTO_DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for d in counts:
            if d in value:
                counts[d] += 1
    for d in [",", ";", "\t"]:
        if counts[d] > 0:
            best = max([",", ";", "\t"], key=lambda x: counts[x])
            return best
    if counts[" "] > 0:
        return " "
    return ","


def _quote_item(text: str, mode: str, sep: str) -> str:
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "auto":
        needs_quote = (sep in text) or re.search(r"\s|[\"']", text) is not None
        if needs_quote:
            return _quote_item(text, "double", sep)
    return text


def column_to_row(df: pd.DataFrame, column: str, delimiter: str = "auto",
                  connector: Optional[str] = None, prefix: str = "", suffix: str = "",
                  quote_mode: str = "none") -> pd.DataFrame:
    """列转行：将某列中以分隔符连接的多个值拆分为多行。

    connector 非空时，额外生成“合并文本”列，将同一原始记录的拆分结果用连接符串接。
    """
    _ensure_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}")
    if delimiter in (None, "", "auto"):
        sep = detect_delimiter(df[column])
    else:
        sep = delimiter

    work = df.copy().reset_index(drop=True)
    work.insert(0, "原始行号", list(range(1, len(work) + 1)))

    def split_cell(value):
        if pd.isna(value):
            return []
        return [part.strip() for part in str(value).split(sep) if part.strip() != ""]

    work[column] = work[column].map(split_cell)
    work = work.explode(column, ignore_index=True)
    work = work[work[column].notna()].reset_index(drop=True)
    work[column] = work[column].map(
        lambda s: f"{prefix}{_quote_item(str(s), quote_mode, sep)}{suffix}"
    )

    if connector:
        merged = work.groupby("原始行号")[column].agg(lambda items: connector.join(items))
        work["合并文本"] = work["原始行号"].map(merged)
    return work


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------
def load_mapping_table(path: str) -> Dict[str, str]:
    """读取枚举映射表：第一列为原值，第二列为替换值，首行为表头。"""
    path = path.strip().strip('"')
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        raw = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        raw = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx / .xls / .csv 格式")
    if raw.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、替换值）")
    raw = raw.iloc[:, :2].dropna()
    mapping = {str(k).strip(): str(v).strip() for k, v in zip(raw.iloc[:, 0], raw.iloc[:, 1])}
    if not mapping:
        raise ValueError("映射文件中没有有效的映射条目")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：按映射表替换字段中的取值。"""
    _ensure_column(df, column)
    if not mapping:
        raise ValueError("映射表为空")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df: pd.DataFrame, columns: Sequence[str], decimal_places: int = 2,
                   percentage: bool = False, scientific_notation: bool = False) -> pd.DataFrame:
    """数值格式化：小数位数、百分比、科学计数法（科学计数法优先于百分比）。"""
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数")
    result = df.copy()
    for col in columns:
        _ensure_column(result, col)
        if not pd.api.types.is_numeric_dtype(result[col]) or pd.api.types.is_bool_dtype(result[col]):
            raise ValueError(f"字段 {col} 不是数值型字段，无法格式化")
        values = result[col].astype(float)
        if percentage:
            values = values * 100
        if scientific_notation:
            result[col] = values.map(
                lambda v: "" if pd.isna(v) else f"{v:.{decimal_places}e}"
            )
        elif percentage:
            result[col] = values.map(
                lambda v: "" if pd.isna(v) else f"{v:.{decimal_places}f}%"
            )
        else:
            result[col] = values.round(decimal_places)
    return result


def normalize_date_format(date_format: Optional[str]) -> str:
    """规范化日期格式：ISO 或合法的 strftime 格式。"""
    text = (date_format or "").strip()
    if text == "" or text.upper() == "ISO":
        return ISO_DATE_FORMAT
    try:
        pd.Timestamp(2020, 1, 2).strftime(text)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{text}") from exc
    return text


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = ISO_DATE_FORMAT) -> pd.DataFrame:
    """日期标准化：无法解析的值保持原样。"""
    _ensure_column(df, column)
    fmt = normalize_date_format(date_format)
    result = df.copy()
    original = result[column].tolist()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    new_values = []
    for orig, ts in zip(original, parsed):
        if pd.isna(ts):
            new_values.append(orig)
        else:
            new_values.append(ts.strftime(fmt))
    result[column] = new_values
    return result


def _string_function(mode: str):
    if mode == "upper":
        return str.upper
    if mode == "lower":
        return str.lower
    if mode == "title":
        return str.title
    if mode == "strip":
        return str.strip
    if mode == "remove_spaces":
        return lambda s: re.sub(r"\s+", "", s)
    if mode == "filter_special":
        return lambda s: _SPECIAL_CHAR_RE.sub("", s)
    raise ValueError(f"不支持的字符串处理模式：{mode}")


def process_strings(df: pd.DataFrame, columns: Sequence[str], mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去空格、过滤特殊字符。"""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    fn = _string_function(mode)
    result = df.copy()
    for col in columns:
        _ensure_column(result, col)
        result[col] = result[col].map(
            lambda v: fn(str(v)) if pd.notna(v) else v
        )
    return result


@dataclass
class FormattingRule:
    """格式化规则，可应用于数据框以用于导出前的统一格式化。"""
    decimal_places: int = 2
    percentage: bool = False
    scientific_notation: bool = False
    date_format: str = ISO_DATE_FORMAT
    string_processing_mode: Optional[str] = None
    mapping_table: Optional[Dict[str, str]] = None
    mapping_path: Optional[str] = None

    def describe(self) -> List[str]:
        mapping_text = self.mapping_path if self.mapping_path else "未使用"
        return [
            f"小数位数：{self.decimal_places}",
            f"百分比格式：{'是' if self.percentage else '否'}",
            f"科学计数法：{'是' if self.scientific_notation else '否'}",
            f"日期格式：{self.date_format}",
            f"字符串处理模式：{self.string_processing_mode or '不处理'}",
            f"枚举映射文件：{mapping_text}",
        ]

    def apply(self, df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
        """按字段类型应用规则：数值格式化、日期标准化、枚举替换与字符串处理。"""
        result = df.copy()
        target = list(columns) if columns else list(result.columns)
        for col in target:
            _ensure_column(result, col)
            kind = classify_field_type(result[col])
            if kind == FIELD_NUMERIC:
                result = format_numeric(result, [col], self.decimal_places,
                                        self.percentage, self.scientific_notation)
            elif kind == FIELD_DATE:
                result = standardize_dates(result, col, self.date_format)
            else:
                if self.mapping_table:
                    result = replace_enum_values(result, col, self.mapping_table)
                if self.string_processing_mode:
                    result = process_strings(result, [col], self.string_processing_mode)
        return result
