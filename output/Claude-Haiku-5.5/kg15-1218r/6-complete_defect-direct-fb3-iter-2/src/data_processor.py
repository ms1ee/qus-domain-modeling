"""数据格式操作、内容清洗与格式化模块。"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

try:
    from . import analysis
except ImportError:  # pragma: no cover
    import analysis

QUOTE_MODES = ("none", "single", "double")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_ACTIONS = ("mark", "remove", "clip", "median")
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_space", "remove_special")
RULE_TYPES = ("enum", "numeric", "date", "string")

_SPECIAL_CHARS = re.compile(r"[^\w\s]", re.UNICODE)


def _check_columns(df, columns):
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在: {', '.join(missing)}")


def _quote_text(text, mode):
    """按文本标记模式包裹文本，内部引号按规则转义。"""
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    return text


def _decorate(value, prefix, suffix):
    return f"{prefix}{value}{suffix}"


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def row_to_column(df, key_col, value_cols, delimiter=",", prefix="", suffix="", connector=""):
    """行转列：按聚合关键字段分组，将值字段内容合并为一个单元格。

    - 同一记录内多个值字段之间使用 connector 连接；
    - 每个值使用 prefix / suffix 包裹；
    - 不同记录之间使用 delimiter 分隔。
    返回包含 [key_col, "合并结果"] 两列的 DataFrame。
    """
    value_cols = list(value_cols)
    if not value_cols:
        raise ValueError("请至少选择一个值字段。")
    _check_columns(df, [key_col] + value_cols)
    if key_col in value_cols:
        raise ValueError("值字段不能包含聚合关键字段。")

    work = df[[key_col] + value_cols].copy()

    def build_record(row):
        parts = []
        for col in value_cols:
            val = row[col]
            if pd.isna(val):
                continue
            parts.append(_decorate(val, prefix, suffix))
        return connector.join(parts)

    work["_record"] = work.apply(build_record, axis=1)
    work = work[work["_record"] != ""]
    grouped = (
        work.groupby(key_col, sort=False, dropna=False)["_record"]
        .apply(lambda s: delimiter.join(s))
        .reset_index()
    )
    grouped.columns = [key_col, "合并结果"]
    return grouped


def column_to_row_join(df, value_cols, delimiter=",", prefix="", suffix="", quote="none"):
    """列转行（逐行模式）：每行的所选字段合并为一个字符串，支持文本标记。

    quote: none / single / double
    返回包含 [行号, 合并结果] 的 DataFrame。
    """
    value_cols = list(value_cols)
    if not value_cols:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, value_cols)
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记模式必须为 none / single / double。")

    rows = []
    for idx, (_, row) in enumerate(df[value_cols].iterrows(), start=1):
        parts = []
        for col in value_cols:
            val = row[col]
            if pd.isna(val):
                continue
            parts.append(_quote_text(_decorate(val, prefix, suffix), quote))
        rows.append({"行号": idx, "合并结果": delimiter.join(parts)})
    return pd.DataFrame(rows, columns=["行号", "合并结果"])


def column_to_row_melt(df, id_cols, value_cols):
    """列转行（逐列展开）：将多个字段转换为 字段/值 的长格式表。"""
    value_cols = list(value_cols)
    id_cols = list(id_cols or [])
    if not value_cols:
        raise ValueError("请至少选择一个需要转换的字段。")
    _check_columns(df, id_cols + value_cols)
    return pd.melt(df, id_vars=id_cols or None, value_vars=value_cols,
                   var_name="字段", value_name="值")


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_file(path):
    """读取枚举映射表：首行为表头，第一列为原值，第二列为新值。"""
    try:
        if path.lower().endswith(".csv"):
            table = pd.read_csv(path, dtype=str)
        else:
            table = pd.read_excel(path, dtype=str)
    except Exception as exc:
        raise ValueError(f"读取映射表失败: {exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：根据键值映射表替换字段中的值，未匹配的保持不变。"""
    _check_columns(df, [column])
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("映射表不能为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v)
    )
    return result


def format_numeric(df, column, mode="decimal", decimals=2):
    """数值格式化：保留小数位 / 百分比 / 科学计数法。"""
    _check_columns(df, [column])
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化方式必须为 decimal / percent / scientific。")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    series = pd.to_numeric(result[column], errors="coerce")
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """日期标准化：无法解析的值保持原样。"""
    _check_columns(df, [column])
    if not fmt:
        raise ValueError("日期格式不能为空。")
    result = df.copy()
    parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def _transform_text(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return text.strip()
    if mode == "remove_space":
        return re.sub(r"\s+", "", text)
    if mode == "remove_special":
        return _SPECIAL_CHARS.sub("", text)
    return text


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else _transform_text(str(v), mode)
    )
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式化规则（用于导出）。

    rule 格式:
      {"type": "enum", "column": c, "mapping": {...}}
      {"type": "numeric", "column": c, "mode": m, "decimals": d}
      {"type": "date", "column": c, "format": f}
      {"type": "string", "column": c, "mode": m}
    """
    result = df.copy()
    for rule in rules or []:
        kind = rule.get("type")
        col = rule.get("column")
        if col not in result.columns:
            continue
        if kind == "enum":
            result = replace_enum(result, col, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, col, rule.get("mode", "decimal"),
                                    rule.get("decimals", 2))
        elif kind == "date":
            result = standardize_dates(result, col, rule.get("format", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, col, rule.get("mode", "trim"))
        else:
            raise ValueError(f"未知的格式化规则类型: {kind}")
    return result


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def missing_by_field(df):
    """按字段统计缺失情况。"""
    n = len(df)
    counts = [int(v) for v in df.isna().sum().values]
    return pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": counts,
        "缺失比例": [round(c / n, 4) if n else 0.0 for c in counts],
    })


def missing_by_record(df):
    """按记录统计缺失情况，仅返回存在缺失的记录。"""
    n = len(df)
    total_cols = max(len(df.columns), 1)
    counts = [int(v) for v in df.isna().sum(axis=1).values]
    detail = pd.DataFrame({
        "行号": list(range(1, n + 1)),
        "缺失字段数": counts,
        "缺失比例": [round(c / total_cols, 4) for c in counts],
    })
    return detail[detail["缺失字段数"] > 0].reset_index(drop=True)


def delete_missing(df, how="any", subset=None):
    """删除缺失值记录。how: any(任一缺失即删除) / all(全部缺失才删除)。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 any 或 all。")
    if subset:
        _check_columns(df, subset)
    return df.dropna(how=how, subset=list(subset) if subset else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """填充指定字段的缺失值，返回填充后的 DataFrame。

    method: mean(均值) / median(中位数) / mode(众数) / zero(填0) / ffill(向前填充) / bfill(向后填充)
    """
    analysis.require_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}，可选: {', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median", "zero"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值、中位数、填0 仅适用于数值型字段。")
        if method == "mean":
            value = series.mean()
        elif method == "median":
            value = series.median()
        else:
            value = 0
        if pd.isna(value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


# ---------------------------------------------------------------------------
# 异常值与标准化
# ---------------------------------------------------------------------------

def handle_outliers(df, column, action):
    """异常值处理（基于IQR边界）。

    action: mark(标记) / remove(删除异常行) / clip(截断到边界) / median(替换为中位数)
    """
    analysis.require_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式必须为 mark / remove / clip / median。")
    lower, upper, _, _ = analysis.iqr_bounds(df[column])
    values = pd.to_numeric(df[column], errors="coerce")
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif action == "remove":
        result = result[~mask.values].reset_index(drop=True)
    elif action == "clip":
        result[column] = values.clip(lower, upper)
    else:
        median = values[~mask].median()
        result[column] = values.mask(mask, median)
    return result


def zscore_normalize(df, column, new_column=None):
    """Z-score标准化，新增列保存标准化结果（默认列名为 {字段}_zscore）。"""
    analysis.require_numeric(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    mean = values.mean()
    std = values.std()
    name = new_column or f"{column}_zscore"
    result = df.copy()
    if pd.isna(std) or std == 0:
        result[name] = pd.Series(0.0, index=df.index).where(values.notna())
    else:
        result[name] = (values - mean) / std
    return result
