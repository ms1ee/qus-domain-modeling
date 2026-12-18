"""数据格式操作与数据清洗函数：行列转换、格式化、缺失值处理与异常值处理。"""
import os
import re
import warnings

import numpy as np
import pandas as pd

import analysis
from utils import try_numeric

DELIMITER_CANDIDATES = [",", ";", "\t", " "]

FILL_METHOD_ALIASES = {
    "mean": "mean", "average": "mean", "avg": "mean",
    "median": "median", "med": "median",
    "mode": "mode", "most_frequent": "mode", "most frequent": "mode", "众数": "mode",
    "zero": "zero", "0": "zero", "fill_zero": "zero", "constant": "zero",
    "ffill": "ffill", "pad": "ffill", "forward": "ffill", "forward_fill": "ffill",
    "bfill": "bfill", "backfill": "bfill", "backward": "bfill", "backward_fill": "bfill",
    "drop": "drop", "dropna": "drop", "delete": "drop", "remove": "drop",
}


# ---------------------------------------------------------------- 行列转换
def detect_delimiter(series):
    """自动识别序列中最常见的分隔符（逗号/分号/空格/Tab）。"""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for d in DELIMITER_CANDIDATES:
            counts[d] += value.count(d)
    best = max(DELIMITER_CANDIDATES, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def row_to_column(df, key_columns, pivot_column, value_column, agg="first",
                  connector="_", prefix="", suffix=""):
    """行转列：以 key_columns 为行索引，pivot_column 的取值展开为列，值取自 value_column。"""
    if not key_columns:
        raise ValueError("请至少指定一个聚合关键字段。")
    for col in list(key_columns) + [pivot_column, value_column]:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    if agg == "join":
        def aggfunc(values):
            return connector.join(str(v) for v in values.dropna())
    elif agg in ("first", "sum", "mean", "count"):
        aggfunc = agg
    else:
        raise ValueError(f"不支持的聚合方式：{agg}")
    result = df.pivot_table(index=key_columns, columns=pivot_column,
                            values=value_column, aggfunc=aggfunc)
    result.columns = [f"{prefix}{c}{suffix}" for c in result.columns]
    result = result.reset_index()
    result.columns.name = None
    return result


def split_column_to_rows(df, column, delimiter=None):
    """列转行（拆分）：按分隔符拆分单元格并展开为多行；delimiter 为 None 时自动识别。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    delim = delimiter if delimiter else detect_delimiter(df[column])
    pattern = r"\s+" if delim == " " else re.escape(delim)

    def split_value(value):
        if pd.isna(value):
            return [np.nan]
        parts = [p.strip() for p in re.split(pattern, str(value))]
        parts = [p for p in parts if p != ""]
        return parts if parts else [np.nan]

    out = df.copy()
    out[column] = out[column].map(split_value)
    return out.explode(column, ignore_index=True)


def quote_value(value, mode="none", delimiter=","):
    """文本标记：none 不加引号；auto 含分隔符或引号时加双引号；double 始终双引号；single 始终单引号。"""
    text = str(value)
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "\\'") + "'"
    if mode == "auto":
        if any(ch in text for ch in (delimiter, '"', "\n", "\t")):
            return '"' + text.replace('"', '""') + '"'
    return text


def merge_rows_to_text(df, columns, delimiter=",", quote_mode="none", prefix="",
                       suffix="", connector="", include_names=False, new_column="合并结果"):
    """逐行合并：将每行选定字段合并为一个文本，支持分隔符、前后缀、连接符与文本标记。"""
    if not columns:
        raise ValueError("请至少选择一个参与合并的字段。")
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    merged = []
    for _, row in df[columns].iterrows():
        items = []
        for col in columns:
            value = row[col]
            if pd.isna(value):
                continue
            text = prefix + quote_value(value, quote_mode, delimiter) + suffix
            if include_names:
                text = f"{col}{connector}{text}"
            items.append(text)
        merged.append(delimiter.join(items))
    out = df.copy()
    out[new_column] = merged
    return out


# ---------------------------------------------------------------- 数据格式化
def load_mapping_file(path):
    """读取枚举映射文件（csv/xlsx/xls），第一列为原值，第二列为新值，返回字典。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv/xlsx/xls 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：第一列为原值，第二列为新值。")
    df = df.iloc[:, :2].dropna(subset=[df.columns[0]])
    mapping = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value)
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：按映射表替换字段中的值，未命中的保持原样。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    out = df.copy()
    out[column] = out[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v)
    return out


def format_numeric(df, columns, decimals=2, mode="fixed"):
    """数值格式化：固定小数位 / 百分比 / 科学计数法。"""
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            raise KeyError(f"字段不存在：{col}")
        series = try_numeric(out[col])
        if series is None:
            raise ValueError(f"字段 '{col}' 不是数值型字段，无法格式化。")
        if mode == "fixed":
            out[col] = series.round(decimals)
        elif mode == "percent":
            out[col] = series.map(
                lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else np.nan)
        elif mode == "scientific":
            out[col] = series.map(
                lambda x: f"{x:.{decimals}e}" if pd.notna(x) else np.nan)
        else:
            raise ValueError(f"不支持的数值格式化方式：{mode}")
    return out


def format_date(df, column, date_format="%Y-%m-%d"):
    """日期标准化：解析为日期后按指定格式（如 ISO 8601 或自定义）输出。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    out = df.copy()
    src = out[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(src, errors="coerce")
    if int(src.notna().sum()) > 0 and int(parsed.notna().sum()) == 0:
        raise ValueError(f"字段 '{column}' 中没有可识别的日期数据。")
    try:
        out[column] = parsed.dt.strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{exc}") from exc
    return out


STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "trim": str.strip,
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", t),
}


def format_strings(df, columns, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in STRING_FUNCS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = STRING_FUNCS[mode]
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            raise KeyError(f"字段不存在：{col}")
        out[col] = out[col].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return out


# ---------------------------------------------------------------- 缺失值处理
def missing_statistics(df):
    """缺失值统计：按字段与按记录两个维度。"""
    total = len(df)
    miss = df.isna()
    field_counts = miss.sum().values.astype(int)
    field_ratio = field_counts / total if total else np.zeros(len(df.columns))
    field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": field_counts,
        "缺失比例": field_ratio,
    })
    per_row = miss.sum(axis=1)
    record = {
        "总记录数": total,
        "含缺失值记录数": int((per_row > 0).sum()),
        "完整记录数": int((per_row == 0).sum()),
        "含缺失值记录比例": float((per_row > 0).mean()) if total else 0.0,
    }
    return {"field": field, "record": record}


def drop_missing(df, how="any", subset=None):
    """删除缺失值所在记录。how: any 任一缺失即删除；all 全部缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则必须为 any 或 all。")
    return df.dropna(how=how, subset=subset or None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """填充缺失值。method: mean/median/mode/zero/ffill/bfill/drop（支持常见别名），返回填充后的 DataFrame。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    out = df.copy()
    key = str(method).strip().lower()
    if key not in FILL_METHOD_ALIASES:
        raise ValueError(f"不支持的缺失值填充方式：{method}")
    key = FILL_METHOD_ALIASES[key]
    if key in ("mean", "median"):
        numeric = try_numeric(out[column])
        if numeric is None:
            raise ValueError(f"字段 '{column}' 不是数值型字段，无法使用 {key} 填充。")
        value = numeric.mean() if key == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError(f"字段 '{column}' 没有有效数值，无法计算填充值。")
        out[column] = numeric.fillna(value)
    elif key == "mode":
        modes = out[column].dropna().mode()
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有可用于计算众数的数据。")
        out[column] = out[column].fillna(modes.iloc[0])
    elif key == "zero":
        out[column] = out[column].fillna(0)
    elif key == "ffill":
        out[column] = out[column].ffill()
    elif key == "bfill":
        out[column] = out[column].bfill()
    elif key == "drop":
        out = out.dropna(subset=[column]).reset_index(drop=True)
    return out


# ---------------------------------------------------------------- 异常值处理
def compute_outlier_mask(df, column, method="iqr", threshold=3.0):
    """计算异常值布尔掩码。method: iqr 或 zscore。"""
    series = analysis.numeric_series(df, column)
    lower, upper = analysis.outlier_bounds(series, method, threshold)
    return ((series < lower) | (series > upper)).fillna(False).astype(bool)


def mark_outliers(df, column, method="iqr", threshold=3.0):
    """异常值标记：新增 '{字段}_异常标记' 列（是/否）。"""
    mask = compute_outlier_mask(df, column, method, threshold)
    out = df.copy()
    out[f"{column}_异常标记"] = np.where(mask, "是", "否")
    return out


def replace_outliers(df, column, method="iqr", strategy="clip", threshold=3.0):
    """异常值替换：strategy 为 clip（截断为边界值）或 nan（替换为空值）。"""
    series = analysis.numeric_series(df, column)
    lower, upper = analysis.outlier_bounds(series, method, threshold)
    out = df.copy()
    if strategy == "clip":
        out[column] = series.clip(lower, upper)
    elif strategy == "nan":
        mask = compute_outlier_mask(df, column, method, threshold)
        out[column] = series.mask(mask)
    else:
        raise ValueError(f"不支持的异常值处理方式：{strategy}")
    return out


def zscore_transform(df, column, threshold=3.0):
    """Z-score 标准化：新增 '{字段}_Z分数' 列，并以 |Z|>阈值 标记异常（'{字段}_异常标记'）。"""
    series = analysis.numeric_series(df, column)
    z = analysis.zscore_series(series)
    out = df.copy()
    out[f"{column}_Z分数"] = z.round(4)
    out[f"{column}_异常标记"] = np.where(z.abs() > threshold, "是", "否")
    return out
