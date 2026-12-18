"""数据处理模块：Excel读取、元数据解析、行列转换、数据格式化、枚举映射与缺失值处理。"""

import os
import re
import warnings
from dataclasses import dataclass, field

import pandas as pd

DATA_TYPE_NUMERIC = "数值型"
DATA_TYPE_CATEGORICAL = "分类型"
DATA_TYPE_DATE = "日期型"

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DELIMITER_OPTIONS = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}
TEXT_MARK_MODES = {"none": "", "single": "'", "double": '"'}
NUMBER_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_PROCESS_MODES = ("upper", "lower", "title", "trim", "nospace", "filter")
ISO_DATE_FORMAT = "%Y-%m-%d"
ISO_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S"


# ---------------------------------------------------------------------------
# 基础校验
# ---------------------------------------------------------------------------

def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def _check_numeric(df, column):
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]) or pd.api.types.is_bool_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _check_text_mark(mode):
    if mode not in TEXT_MARK_MODES:
        raise ValueError("文本标记模式无效，可选: none / single / double。")


# ---------------------------------------------------------------------------
# 数据读取与元数据
# ---------------------------------------------------------------------------

def get_sheet_names(file_path):
    """返回 Excel 文件中的所有工作表名称列表。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    with pd.ExcelFile(file_path) as excel:
        return list(excel.sheet_names)


def read_sheets(file_path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    if not sheet_names:
        raise ValueError("未选择任何工作表。")
    frames = pd.read_excel(file_path, sheet_name=list(sheet_names))
    return {name: frames[name] for name in sheet_names}


def infer_data_type(series):
    """推断字段数据类型：数值型 / 日期型 / 分类型。"""
    if pd.api.types.is_bool_dtype(series):
        return DATA_TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return DATA_TYPE_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_TYPE_DATE
    non_null = series.dropna()
    if non_null.empty:
        return DATA_TYPE_CATEGORICAL
    sample = non_null.astype(str).head(50)
    if sample.str.fullmatch(r"\s*[-+]?\d+(\.\d+)?\s*").any():
        return DATA_TYPE_CATEGORICAL
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().all():
            return DATA_TYPE_DATE
    except (ValueError, TypeError, OverflowError):
        pass
    return DATA_TYPE_CATEGORICAL


def get_columns_by_type(df, data_type):
    """返回指定数据类型的字段列表。"""
    return [c for c in df.columns if infer_data_type(df[c]) == data_type]


def get_metadata(df):
    """生成字段元数据表：字段名、数据类型、缺失数、缺失率。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_data_type(series),
            "缺失数": missing,
            "缺失率": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失率"])


def preview_rows(df, n=10):
    """返回前 n 行数据。"""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)


# ---------------------------------------------------------------------------
# 缺失值统计与处理
# ---------------------------------------------------------------------------

def missing_statistics(df):
    """按字段和记录两个维度统计缺失情况。"""
    total_rows = len(df)
    missing_counts = [int(df[c].isna().sum()) for c in df.columns]
    rates = [round(m / total_rows, 4) if total_rows else 0.0 for m in missing_counts]
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing_counts,
        "缺失率": rates,
    })
    with_missing = int(df.isna().any(axis=1).sum()) if total_rows else 0
    record_stats = {
        "总记录数": total_rows,
        "含缺失值记录数": with_missing,
        "含缺失值记录比例": round(with_missing / total_rows, 4) if total_rows else 0.0,
    }
    return {"fields": field_stats, "records": record_stats}


def _convert_custom_value(value, series):
    """将用户输入的自定义填充值转换为与字段类型匹配的值。"""
    text = str(value)
    if pd.api.types.is_numeric_dtype(series):
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError(f"自定义填充值 '{text}' 不是有效数值，无法填充数值型字段。") from exc
    if pd.api.types.is_datetime64_any_dtype(series):
        converted = pd.to_datetime(text, errors="coerce")
        if pd.isna(converted):
            raise ValueError(f"自定义填充值 '{text}' 不是有效日期。")
        return converted
    return text


def handle_missing_values_fill(df, column, method):
    """
    处理指定字段的缺失值。
    method 取值:
      "drop"   - 删除该字段含缺失值的记录
      "mean"   - 均值填充（仅数值型）
      "median" - 中位数填充（仅数值型）
      "mode"   - 众数填充
      其他字符串 - 作为自定义值进行填充
    返回处理后的新 DataFrame。
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    key = str(method).strip().lower()

    if key == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)

    if key in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
            raise ValueError("均值/中位数填充仅适用于数值型字段。")
        fill_value = series.mean() if key == "mean" else series.median()
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数（字段可能全部为空）。")
        fill_value = modes.iloc[0]
    else:
        fill_value = _convert_custom_value(method, series)

    if not isinstance(fill_value, pd.Timestamp) and pd.isna(fill_value):
        raise ValueError("无法计算填充值（字段可能全部为空）。")

    result[column] = series.fillna(fill_value)
    return result


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def detect_delimiter(series, default=","):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    counts = {d: 0 for d in DELIMITER_OPTIONS}
    for value in series.dropna().astype(str):
        for d in DELIMITER_OPTIONS:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else default


def _decorate(text, prefix, suffix, mark_mode):
    """为文本添加文本标记及前缀、后缀。"""
    mark = TEXT_MARK_MODES[mark_mode]
    return f"{prefix}{mark}{text}{mark}{suffix}"


def row_to_column(df, key_column, value_columns=None, connector=",",
                  prefix="", suffix="", text_mark="none"):
    """
    行转列：按聚合键分组，将同一组内各值字段的值用连接符合并为一个单元格。
    value_columns 为空时使用除聚合键外的全部字段。
    """
    _check_column(df, key_column)
    _check_text_mark(text_mark)
    if not value_columns:
        value_columns = [c for c in df.columns if c != key_column]
    for col in value_columns:
        _check_column(df, col)
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        row = {key_column: key}
        for col in value_columns:
            items = [_decorate(str(v), prefix, suffix, text_mark) for v in group[col].dropna()]
            row[col] = connector.join(items)
        rows.append(row)
    return pd.DataFrame(rows, columns=[key_column] + list(value_columns))


def column_to_row(df, column, delimiter=None, prefix="", suffix="", text_mark="none"):
    """
    列转行（逐行模式）：按分隔符拆分指定字段的内容，每个拆分项生成一行，
    其他字段内容保持不变。delimiter 为 None 时自动识别分隔符。
    """
    _check_column(df, column)
    _check_text_mark(text_mark)
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    if delimiter not in DELIMITER_OPTIONS:
        raise ValueError("分隔符无效，可选: 逗号 / 分号 / 空格 / 制表符。")

    records = []
    for row in df.to_dict("records"):
        value = row[column]
        if pd.isna(value):
            records.append(row)
            continue
        items = [p.strip() for p in str(value).split(delimiter)]
        items = [p for p in items if p != ""] or [str(value)]
        for item in items:
            new_row = dict(row)
            new_row[column] = _decorate(item, prefix, suffix, text_mark)
            records.append(new_row)
    return pd.DataFrame(records, columns=list(df.columns))


# ---------------------------------------------------------------------------
# 格式化
# ---------------------------------------------------------------------------

def load_mapping_table(file_path):
    """读取枚举映射表（第一列为原值，第二列为替换值），返回字典。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"映射文件不存在: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        try:
            frame = pd.read_csv(file_path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            frame = pd.read_csv(file_path, dtype=str, encoding="gbk")
    elif ext in SUPPORTED_EXTENSIONS:
        frame = pd.read_excel(file_path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv / .xlsx / .xls 格式。")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）。")
    frame = frame.dropna(subset=[frame.columns[0]])
    keys = frame.iloc[:, 0].astype(str).str.strip()
    values = frame.iloc[:, 1].fillna("").astype(str)
    return dict(zip(keys, values))


def apply_mapping(df, column, mapping):
    """使用映射字典替换指定字段中的枚举值，未匹配的值保持不变。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v)
    )
    return result


def format_numbers(df, columns, decimal_places=2, mode="decimal"):
    """数值格式化：decimal 保留小数位；percent 百分比；scientific 科学计数法。"""
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError("数字格式模式无效，可选: decimal / percent / scientific。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 15:
        raise ValueError("小数位数必须是 0-15 之间的整数。")
    result = df.copy()
    for col in columns:
        _check_numeric(result, col)
        series = result[col]
        if mode == "decimal":
            result[col] = series.round(decimal_places)
        elif mode == "percent":
            result[col] = series.map(
                lambda v, d=decimal_places: v if pd.isna(v) else f"{v * 100:.{d}f}%"
            )
        else:
            result[col] = series.map(
                lambda v, d=decimal_places: v if pd.isna(v) else f"{v:.{d}e}"
            )
    return result


def _resolve_date_format(date_format):
    if date_format == "iso":
        return ISO_DATE_FORMAT
    if date_format == "iso_datetime":
        return ISO_DATETIME_FORMAT
    return date_format


def format_dates(df, column, date_format="iso"):
    """
    日期标准化。date_format: "iso"(YYYY-MM-DD)、"iso_datetime"(YYYY-MM-DDTHH:MM:SS)
    或自定义 strftime 格式字符串。无法解析的原值保持不变。
    """
    _check_column(df, column)
    fmt = _resolve_date_format(str(date_format).strip())
    if not fmt:
        raise ValueError("日期格式不能为空。")
    try:
        pd.Timestamp(2020, 1, 2).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效: {fmt}") from exc
    result = df.copy()
    series = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), series)
    return result


def _apply_string_mode(value, mode):
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return text.strip()
    if mode == "nospace":
        return re.sub(r"\s+", "", text)
    if mode == "filter":
        return re.sub(r"[^\w\s]", "", text)
    return text


def process_strings(df, columns, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in STRING_PROCESS_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    for col in columns:
        _check_column(result, col)
        result[col] = result[col].map(lambda v, m=mode: _apply_string_mode(v, m))
    return result


@dataclass
class FormattingRule:
    """格式化规则，可在导出时统一应用。"""
    decimal_places: int = 2
    number_format: str = "none"      # none / decimal / percent / scientific
    date_format: str = "none"        # none / iso / iso_datetime / 自定义strftime
    string_mode: str = "none"        # none / STRING_PROCESS_MODES
    mapping: dict = field(default_factory=dict)
    mapping_path: str = ""

    def is_empty(self):
        return (self.number_format == "none" and self.date_format == "none"
                and self.string_mode == "none" and not self.mapping)

    def describe(self):
        lines = [
            f"小数位数: {self.decimal_places}",
            f"数字格式: {self.number_format}",
            f"日期格式: {self.date_format}",
            f"字符串处理: {self.string_mode}",
            f"枚举映射: {self.mapping_path if self.mapping else '未配置'}"
            + (f"（{len(self.mapping)} 条）" if self.mapping else ""),
        ]
        return "\n".join(lines)

    def apply(self, df):
        """按规则依次应用：枚举映射 -> 字符串处理 -> 日期标准化 -> 数字格式化。"""
        result = df.copy()
        types = {c: infer_data_type(df[c]) for c in df.columns}
        if self.mapping:
            for col in df.columns:
                if types[col] == DATA_TYPE_CATEGORICAL:
                    result = apply_mapping(result, col, self.mapping)
        if self.string_mode != "none":
            cols = [c for c in df.columns if types[c] == DATA_TYPE_CATEGORICAL]
            result = process_strings(result, cols, self.string_mode)
        if self.date_format != "none":
            for col in df.columns:
                if types[col] == DATA_TYPE_DATE:
                    result = format_dates(result, col, self.date_format)
        if self.number_format != "none":
            cols = [c for c in df.columns if types[c] == DATA_TYPE_NUMERIC]
            if cols:
                result = format_numbers(result, cols, self.decimal_places, self.number_format)
        return result
