"""数据格式操作、缺失值处理与导出格式规则应用模块。"""

import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

TEXT_MARKS = {"none": "", "single": "'", "double": '"'}
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _check_column(df, column)
    if not ptypes.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法执行该操作。")


# ---------------------------------------------------------------- 行列转换

def transform_row_to_column(df, key_columns, value_column, delimiter=",",
                            connector="_", prefix="", suffix=""):
    """行转列：按关键字段分组，将值字段的多条记录合并为一个单元格。

    多个关键字段时，结果中增加“聚合键”列，各关键字段值之间使用 connector 连接。
    """
    if isinstance(key_columns, str):
        key_columns = [key_columns]
    if not key_columns:
        raise ValueError("请至少指定一个聚合关键字段。")
    for col in list(key_columns) + [value_column]:
        _check_column(df, col)
    if value_column in key_columns:
        raise ValueError("值字段不能与关键字段相同。")

    work = df[list(key_columns) + [value_column]].dropna(subset=[value_column]).copy()
    work["__item__"] = work[value_column].astype(str).map(lambda v: f"{prefix}{v}{suffix}")
    merged_col = f"{value_column}_合并"

    records = []
    for key, group in work.groupby(list(key_columns), sort=False, dropna=False):
        key_tuple = key if isinstance(key, tuple) else (key,)
        merged = delimiter.join(group["__item__"].tolist())
        if len(key_columns) == 1:
            record = {key_columns[0]: key_tuple[0]}
        else:
            record = {"聚合键": connector.join("" if _is_missing(v) else str(v) for v in key_tuple)}
        record[merged_col] = merged
        records.append(record)
    return pd.DataFrame(records)


def transform_column_to_row(df, value_columns, delimiter=",", connector="=",
                            prefix="", suffix="", text_mark="none",
                            include_header=False, output_column="合并结果"):
    """列转行（逐行合并模式）：对每一行，将所选字段的值合并为一个字符串。

    text_mark: none / single / double，决定每个值两侧是否加单引号或双引号。
    include_header 为 True 时，每项格式为 字段名 + connector + 值。
    """
    if isinstance(value_columns, str):
        value_columns = [value_columns]
    if not value_columns:
        raise ValueError("请至少选择一个需要合并的字段。")
    for col in value_columns:
        _check_column(df, col)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式无效，可选：不加标记、单引号、双引号。")
    mark = TEXT_MARKS[text_mark]

    def _build(record):
        items = []
        for col in value_columns:
            value = record[col]
            if _is_missing(value):
                continue
            text = str(value)
            if mark:
                text = f"{mark}{text}{mark}"
            if include_header:
                text = f"{col}{connector}{text}"
            items.append(f"{prefix}{text}{suffix}")
        return delimiter.join(items)

    result = df.copy()
    result[output_column] = [_build(rec) for rec in df[list(value_columns)].to_dict("records")]
    return result


# ---------------------------------------------------------------- 格式处理

def _read_csv(path):
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别 CSV 文件编码，请使用 UTF-8 或 GBK 编码。")


def load_mapping_file(path):
    """读取枚举映射表：第一列为原值，第二列为新值（第一行视为表头）。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = _read_csv(path)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    else:
        raise ValueError("映射表仅支持 .csv / .xlsx / .xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if _is_missing(old):
            continue
        mapping[str(old).strip()] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：按映射表将字段中的原值替换为新值。"""
    _check_column(df, column)
    lookup = {str(k).strip(): v for k, v in mapping.items()}

    def _replace(value):
        if _is_missing(value):
            return value
        return lookup.get(str(value).strip(), value)

    result = df.copy()
    result[column] = result[column].map(_replace)
    return result


def format_numeric(df, column, mode="decimal", decimals=2):
    """数值格式化：小数位数(decimal)、百分比(percent)、科学计数法(scientific)。"""
    _require_numeric(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式类型无效，可选：decimal / percent / scientific。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    result = df.copy()
    series = df[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: v if _is_missing(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = series.map(
            lambda v: v if _is_missing(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：解析日期后按指定格式输出，无法解析的值保持原样。"""
    _check_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def process_strings(df, column, mode="strip"):
    """字符串处理：大小写转换、去空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")

    def _process(value):
        if _is_missing(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)

    result = df.copy()
    result[column] = df[column].map(_process)
    return result


def apply_formatting_rules(df, rules):
    """按顺序应用一组导出格式规则，返回新的 DataFrame。"""
    result = df.copy()
    for rule in rules:
        kind = rule.get("type")
        column = rule.get("column")
        if kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column, rule.get("mode", "decimal"),
                                    rule.get("decimals", 2))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("format", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result


# ---------------------------------------------------------------- 缺失值处理

def missing_value_statistics(df):
    """返回 (按字段统计表, 按记录统计表)。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        count = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数": count,
            "缺失比例(%)": round(count / total * 100, 2) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例(%)"])

    per_row = df.isna().sum(axis=1)
    record_rows = []
    for n in range(df.shape[1] + 1):
        count = int((per_row == n).sum())
        if count == 0:
            continue
        record_rows.append({
            "缺失字段数": n,
            "记录数": count,
            "占比(%)": round(count / total * 100, 2) if total else 0.0,
        })
    record_df = pd.DataFrame(record_rows, columns=["缺失字段数", "记录数", "占比(%)"])
    return field_df, record_df


def drop_missing(df, subset=None):
    """删除含缺失值的记录，subset 为 None 时针对全部字段。"""
    return df.dropna(subset=subset)


def handle_missing_values_fill(df, column, method):
    """填充指定字段的缺失值。

    method: mean(均值) / median(中位数) / mode(众数) / zero(0值) / ffill(前向填充) / bfill(后向填充)
    返回填充后的 DataFrame（新对象）。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError("填充方法无效，可选：mean / median / mode / zero / ffill / bfill。")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        _require_numeric(df, column)
        value = series.mean() if method == "mean" else series.median()
        if _is_missing(value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        _require_numeric(df, column)
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result
