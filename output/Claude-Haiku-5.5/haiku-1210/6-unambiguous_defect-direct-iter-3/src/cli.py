"""命令行交互界面：菜单导航、输入校验与各功能流程。"""
import os

import pandas as pd

import analysis as an
import data_loader as dl
import data_processor as dp
import exporter as ex
from state import AppState, StateError

DEFAULT_PREVIEW_ROWS = 5

MAIN_OPTIONS = [
    ("数据导入", "import"),
    ("数据格式操作", "transform"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("历史记录", "history"),
]

DELIMITER_OPTIONS = [
    ("自动识别", "auto"),
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("制表符 Tab", "\t"),
]
QUOTE_MODE_OPTIONS = [
    ("不加文本标记", "none"),
    ("全部条目加标记", "all"),
    ("仅非数值条目加标记", "non_numeric"),
    ("按需加标记（含分隔符/空格/引号等）", "minimal"),
]
QUOTE_CHAR_OPTIONS = [("双引号 \"", '"'), ("单引号 '", "'")]
STRING_OPTIONS = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "filter_special"),
]
NUMBER_STYLE_OPTIONS = [
    ("固定小数位", "fixed"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]
DATE_OPTIONS = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "iso"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "iso_datetime"),
    ("自定义格式（strftime）", "custom"),
]
FILL_OPTIONS = [
    ("均值（数值型）", "mean"),
    ("中位数（数值型）", "median"),
    ("众数", "mode"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
    ("填充为0", "zero"),
]
OUTLIER_ACTION_OPTIONS = [
    ("标记异常值（新增标记列）", "mark"),
    ("截断至边界值", "clip"),
    ("替换为空值", "nan"),
    ("删除异常记录", "remove"),
]
BIN_METHOD_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORR_METHOD_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
ENCODING_OPTIONS = [
    ("UTF-8 带BOM（推荐，Excel可直接打开）", "utf-8-sig"),
    ("UTF-8", "utf-8"),
    ("GBK", "gbk"),
]
CSV_SEP_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符 Tab", "\t")]


class Navigate(Exception):
    """菜单快捷导航信号（m/q/h/g<编号>）。"""

    def __init__(self, target):
        super().__init__(str(target))
        self.target = target


class CancelOperation(Exception):
    """用户取消当前参数选择。"""


# ---------------------------------------------------------------------------
# 基础输入函数
# ---------------------------------------------------------------------------

def choose(title, options, back_label="返回上一级"):
    """显示菜单并返回所选项的值；选择 0 返回 None。"""
    print(f"\n==== {title} ====")
    for index, (label, _) in enumerate(options, 1):
        print(f"  {index}. {label}")
    print(f"  0. {back_label}")
    print("  快捷指令：m=主菜单  h=历史记录  q=退出程序  g<编号>=跳转主菜单模块（如 g2）")
    while True:
        raw = input("请输入功能编号: ").strip().lower()
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        if raw == "m":
            raise Navigate("main")
        if raw == "q":
            raise Navigate("quit")
        if raw == "h":
            raise Navigate("history")
        if raw.startswith("g") and raw[1:].isdigit():
            raise Navigate(("jump", int(raw[1:])))
        if raw.isdigit():
            number = int(raw)
            if number == 0:
                return None
            if 1 <= number <= len(options):
                return options[number - 1][1]
        print(f"输入无效，请输入 0 到 {len(options)} 之间的编号。")


def pick(title, options, back_label="取消"):
    """菜单选择，用户取消时抛出 CancelOperation。"""
    value = choose(title, options, back_label)
    if value is None:
        raise CancelOperation()
    return value


def ask_text(prompt, allow_empty=False):
    while True:
        raw = input(prompt).strip()
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, minimum=None, maximum=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"数值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"数值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt, default=None, minimum=None):
    suffix = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"数值不能小于 {minimum}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {suffix}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_path(prompt, must_exist=True, extensions=None):
    while True:
        raw = input(prompt).strip().strip('"')
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不支持，仅支持：{', '.join(extensions)}")
            continue
        return raw


def _resolve_column(raw, columns):
    if raw in columns:
        return raw
    if raw.isdigit() and 1 <= int(raw) <= len(columns):
        return columns[int(raw) - 1]
    return None


def _print_columns(df):
    print("可用字段：")
    for index, col in enumerate(df.columns, 1):
        print(f"  {index}. {col}")


def ask_column(df, prompt="请选择字段（编号或名称）", numeric=False):
    columns = list(df.columns)
    _print_columns(df)
    while True:
        raw = input(f"{prompt}: ").strip()
        if not raw:
            print("输入不能为空，请重新输入。")
            continue
        column = _resolve_column(raw, columns)
        if column is None:
            print("字段不存在，请重新输入。")
            continue
        if numeric and not an.is_numerical_series(df[column]):
            print("该字段不是数值型字段，请重新选择。")
            continue
        return column


def ask_columns(df, prompt="请输入字段（编号或名称，逗号分隔）", numeric=False):
    columns = list(df.columns)
    _print_columns(df)
    while True:
        raw = input(f"{prompt}: ").strip()
        parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
        if not parts:
            print("请至少输入一个字段。")
            continue
        resolved = []
        bad = []
        for part in parts:
            column = _resolve_column(part, columns)
            if column is None:
                bad.append(part)
            elif column not in resolved:
                resolved.append(column)
        if bad:
            print("以下字段不存在：" + "、".join(bad))
            continue
        if numeric:
            non_numeric = [c for c in resolved if not an.is_numerical_series(df[c])]
            if non_numeric:
                print("以下字段不是数值型：" + "、".join(str(c) for c in non_numeric))
                continue
        return resolved


def ask_index_list(prompt, count):
    while True:
        raw = input(f"{prompt}: ").strip().replace("，", ",")
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print("请至少输入一个编号。")
            continue
        if not all(p.isdigit() for p in parts):
            print("编号必须为整数，请重新输入。")
            continue
        numbers = []
        for p in parts:
            n = int(p)
            if not 1 <= n <= count:
                break
            if n not in numbers:
                numbers.append(n)
        else:
            return numbers
        print(f"编号必须在 1 到 {count} 之间，请重新输入。")


def run_action(func, *args):
    """执行功能动作，统一捕获并以中文提示错误。"""
    try:
        func(*args)
    except (Navigate, EOFError, KeyboardInterrupt):
        raise
    except CancelOperation:
        print("已取消当前操作。")
    except Exception as exc:
        print(f"操作失败：{exc}")


def menu_loop(title, options, handlers, state):
    while True:
        option = choose(title, options)
        if option is None:
            return
        run_action(handlers[option], state)


def _print_table(df):
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.to_string(index=False))


def _print_data_shape(df):
    print(f"当前数据规模：{len(df)} 行 × {len(df.columns)} 列")


def _print_current_preview(state, rows=10):
    df = state.current_df
    _print_data_shape(df)
    _print_table(df.head(rows))


def _output_dir(state):
    default = os.path.join(state.output_dir, "exports")
    raw = input(f"输出目录（回车默认 {default}）: ").strip().strip('"')
    return raw or default


def _describe_rule(rule):
    kind = rule.get("type")
    if kind == "enum":
        return f"枚举替换 字段={rule['column']} 映射条目={len(rule['mapping'])}"
    if kind == "number":
        return f"数值格式化 字段={rule['column']} 小数位={rule.get('decimals', 2)} 方式={rule.get('style', 'fixed')}"
    if kind == "date":
        return f"日期标准化 字段={rule['column']} 格式={rule.get('fmt', 'iso')}"
    if kind == "string":
        return f"字符串处理 字段={rule['column']} 模式={rule['mode']}"
    return str(rule)


def _add_rule_if_wanted(state, rule):
    if ask_yes_no("是否将该操作加入导出格式化规则？", default=False):
        state.format_rules.append(rule)
        print("已加入导出格式化规则。")


def _resolve_formatter(state):
    if not state.format_rules:
        return None
    if ask_yes_no(f"是否应用已配置的 {len(state.format_rules)} 条导出格式化规则？", default=True):
        return ex.build_formatter(state.format_rules)
    return None


def print_metadata(df):
    _print_data_shape(df)
    _print_table(dl.get_metadata(df))


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def action_import(state):
    path = ask_path("请输入Excel文件路径(.xlsx/.xls): ", extensions=dl.SUPPORTED_EXTENSIONS)
    sheets = dl.list_sheets(path)
    print(f"检测到 {len(sheets)} 个工作表：")
    for index, name in enumerate(sheets, 1):
        print(f"  {index}. {name}")
    mode = pick("导入方式", [
        ("导入单个工作表", "single"),
        ("导入多个工作表", "multi"),
        ("批量导入全部工作表", "all"),
    ])
    if mode == "single":
        number = ask_int("请输入工作表编号", minimum=1, maximum=len(sheets))
        selected = [sheets[number - 1]]
    elif mode == "multi":
        numbers = ask_index_list("请输入工作表编号（逗号分隔，如 1,3）", len(sheets))
        selected = [sheets[n - 1] for n in numbers]
    else:
        selected = sheets
    datasets = dl.load_sheets(path, selected)
    state.set_source(path, datasets)
    print(f"已导入 {len(datasets)} 个工作表，当前工作表：{state.current_sheet}")
    print_metadata(state.current_df)


def action_metadata(state):
    print_metadata(state.require_data())


def action_preview(state):
    df = state.require_data()
    rows = ask_int("请输入预览行数", default=DEFAULT_PREVIEW_ROWS, minimum=1, maximum=1000)
    _print_table(dl.preview_data(df, rows))


def action_switch_sheet(state):
    if not state.sheet_names:
        raise StateError("尚未导入任何工作表")
    if len(state.sheet_names) == 1:
        print("当前只导入了一个工作表。")
        return
    for index, name in enumerate(state.sheet_names, 1):
        marker = " (当前)" if name == state.current_sheet else ""
        print(f"  {index}. {name}{marker}")
    number = ask_int("请输入要切换的工作表编号", minimum=1, maximum=len(state.sheet_names))
    state.switch_sheet(state.sheet_names[number - 1])
    print(f"已切换到工作表：{state.current_sheet}")


def action_list_sheets(state):
    if not state.sheet_names:
        print("尚未导入任何工作表。")
        return
    for index, name in enumerate(state.sheet_names, 1):
        marker = " (当前)" if name == state.current_sheet else ""
        rows = len(state.datasets[name])
        print(f"  {index}. {name}{marker}  行数={rows}")


def run_import(state):
    options = [
        ("导入Excel文件（单个/多个/全部工作表）", "load"),
        ("查看当前数据元数据", "meta"),
        ("数据预览", "preview"),
        ("切换当前工作表", "switch"),
        ("查看已导入工作表列表", "list"),
    ]
    handlers = {
        "load": action_import,
        "meta": action_metadata,
        "preview": action_preview,
        "switch": action_switch_sheet,
        "list": action_list_sheets,
    }
    menu_loop("数据导入", options, handlers, state)


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def action_rows_to_columns(state):
    df = state.require_data()
    key = ask_column(df, "请选择聚合键字段")
    value = ask_column(df, "请选择值字段")
    while value == key:
        print("值字段不能与聚合键字段相同，请重新选择。")
        value = ask_column(df, "请选择值字段")
    header = None
    if ask_yes_no("是否按某字段取值生成多列（透视）？", default=False):
        header = ask_column(df, "请选择列标题字段")
        while header in (key, value):
            print("列标题字段不能与聚合键或值字段相同，请重新选择。")
            header = ask_column(df, "请选择列标题字段")
    raw_connector = input("请输入中间连接符（直接回车使用 \", \"）: ")
    connector = raw_connector if raw_connector != "" else ", "
    prefix = ask_text("前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("后缀文本（可留空）: ", allow_empty=True)
    result = dp.rows_to_columns(df, key, value, header, connector, prefix, suffix)
    state.update_current(
        result, "行转列",
        f"聚合键={key}, 值字段={value}, 列标题={header}, 连接符={connector!r}, 前缀={prefix!r}, 后缀={suffix!r}",
    )
    print("行转列完成。")
    _print_current_preview(state)


def action_columns_to_rows(state):
    df = state.require_data()
    columns = ask_columns(df, "请选择要拆分的字段（逗号分隔）")
    delimiter = pick("分隔符选择", DELIMITER_OPTIONS)
    delimiter_value = None if delimiter == "auto" else delimiter
    quote_mode = pick("文本标记模式", QUOTE_MODE_OPTIONS)
    quote_char = '"'
    if quote_mode != "none":
        quote_char = pick("文本标记符号", QUOTE_CHAR_OPTIONS)
    prefix = ask_text("前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("后缀文本（可留空）: ", allow_empty=True)
    connector = ask_text("字段名与值之间的连接符（可留空，留空则不拼接字段名）: ", allow_empty=True)
    result = dp.columns_to_rows(
        df, columns, delimiter_value, quote_mode, quote_char, prefix, suffix, connector
    )
    detected = "自动" if delimiter_value is None else repr(delimiter_value)
    state.update_current(
        result, "列转行",
        f"字段={columns}, 分隔符={detected}, 标记={quote_mode}, 前缀={prefix!r}, 后缀={suffix!r}, 连接符={connector!r}",
    )
    print(f"列转行完成，共生成 {len(result)} 行。")
    _print_current_preview(state)


def action_enum_replace(state):
    df = state.require_data()
    path = ask_path("请输入映射文件路径(.json/.csv/.xlsx)，第一列原始值、第二列目标值: ",
                    extensions=(".json", ".csv", ".xlsx", ".xls"))
    mapping = dp.load_mapping_file(path)
    column = ask_column(df, "请选择需要替换的字段")
    result = dp.replace_enum(df, column, mapping)
    changed = int((result[column].astype(str) != df[column].astype(str)).sum())
    state.update_current(result, "枚举值替换", f"字段={column}, 映射条目={len(mapping)}, 替换记录数={changed}")
    print(f"枚举值替换完成，共替换 {changed} 条记录。")
    _add_rule_if_wanted(state, {"type": "enum", "column": column, "mapping": mapping})


def action_number_format(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段", numeric=True)
    decimals = ask_int("请输入小数位数", default=2, minimum=0, maximum=15)
    style = pick("数值格式", NUMBER_STYLE_OPTIONS)
    result = dp.format_numeric(df, column, decimals, style)
    state.update_current(result, "数值格式化", f"字段={column}, 小数位={decimals}, 方式={style}")
    print("数值格式化完成。")
    _print_current_preview(state, 5)
    _add_rule_if_wanted(state, {"type": "number", "column": column, "decimals": decimals, "style": style})


def action_date_standardize(state):
    df = state.require_data()
    column = ask_column(df, "请选择日期字段")
    choice = pick("日期格式", DATE_OPTIONS)
    if choice == "custom":
        fmt = ask_text("请输入自定义格式（如 %Y/%m/%d）: ")
    else:
        fmt = choice
    result = dp.standardize_dates(df, column, fmt)
    state.update_current(result, "日期标准化", f"字段={column}, 格式={fmt}")
    print("日期标准化完成。")
    _print_current_preview(state, 5)
    _add_rule_if_wanted(state, {"type": "date", "column": column, "fmt": fmt})


def action_string_process(state):
    df = state.require_data()
    column = ask_column(df, "请选择字符串字段")
    mode = pick("字符串处理模式", STRING_OPTIONS)
    result = dp.process_strings(df, column, mode)
    state.update_current(result, "字符串处理", f"字段={column}, 模式={mode}")
    print("字符串处理完成。")
    _print_current_preview(state, 5)
    _add_rule_if_wanted(state, {"type": "string", "column": column, "mode": mode})


def action_manage_rules(state):
    if not state.format_rules:
        print("当前没有导出格式化规则。")
        return
    for index, rule in enumerate(state.format_rules, 1):
        print(f"  {index}. {_describe_rule(rule)}")
    option = pick("规则管理", [("清空全部规则", "clear"), ("删除指定规则", "delete")])
    if option == "clear":
        state.format_rules.clear()
        print("已清空全部导出格式化规则。")
    else:
        number = ask_int("请输入要删除的规则编号", minimum=1, maximum=len(state.format_rules))
        removed = state.format_rules.pop(number - 1)
        print(f"已删除规则：{_describe_rule(removed)}")


def run_transform(state):
    options = [
        ("行转列（聚合键 + 值字段，可透视）", "r2c"),
        ("列转行（逐项拆分，自动识别分隔符）", "c2r"),
        ("枚举值替换（映射表）", "enum"),
        ("数值格式化（小数位/百分比/科学计数法）", "number"),
        ("日期标准化（ISO 8601/自定义）", "date"),
        ("字符串处理（大小写/去空格/过滤特殊字符）", "string"),
        ("管理导出格式化规则", "rules"),
    ]
    handlers = {
        "r2c": action_rows_to_columns,
        "c2r": action_columns_to_rows,
        "enum": action_enum_replace,
        "number": action_number_format,
        "date": action_date_standardize,
        "string": action_string_process,
        "rules": action_manage_rules,
    }
    menu_loop("数据格式操作", options, handlers, state)


# ---------------------------------------------------------------------------
# 数据内容清洗
# ---------------------------------------------------------------------------

def action_missing_stats(state):
    df = state.require_data()
    result = dp.missing_statistics(df)
    summary = result["summary"]
    print(f"总记录数：{summary['总记录数']}")
    print(f"含缺失值记录数：{summary['含缺失值记录数']}")
    print(f"含缺失值记录比例：{summary['含缺失值记录比例']:.2%}")
    print("\n按字段统计：")
    _print_table(result["by_field"])
    print("\n按记录统计（每条记录的缺失字段数分布）：")
    _print_table(result["by_record"])


def action_missing_handle(state):
    df = state.require_data()
    option = pick("缺失值处理方式", [("删除含缺失值的记录", "drop"), ("填充缺失值", "fill")])
    if option == "drop":
        subset = None
        if ask_yes_no("是否仅依据指定字段判断缺失？", default=False):
            subset = ask_columns(df, "请输入判断字段（编号或名称，逗号分隔）")
        how = pick("删除规则", [("任一判断字段缺失即删除", "any"), ("所有判断字段均缺失才删除", "all")])
        result = dp.drop_missing(df, subset, how)
        removed = len(df) - len(result)
        state.update_current(
            result, "删除缺失值",
            f"判断字段={subset if subset else '全部字段'}, 规则={how}, 删除记录数={removed}",
        )
        print(f"已删除 {removed} 条记录。")
    else:
        column = ask_column(df, "请选择需要填充的字段")
        method = pick("填充方式", FILL_OPTIONS)
        before = int(df[column].isna().sum())
        result = dp.handle_missing_values_fill(df, column, method)
        after = int(result[column].isna().sum())
        state.update_current(
            result, "缺失值填充",
            f"字段={column}, 方式={method}, 填充数量={before - after}",
        )
        print(f"已填充 {before - after} 个缺失值。")


def action_iqr_detect(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段", numeric=True)
    lower, upper = an.iqr_bounds(df[column])
    outliers = an.detect_outliers_iqr(df, column)
    count = len(outliers)
    print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}")
    print(f"异常值数量：{count}（占比 {count / len(df):.2%}）" if len(df) else "数据为空")
    if count:
        _print_table(outliers.head(20))
    state.record(
        "IQR异常检测",
        f"字段={column}, 下界={lower:.4f}, 上界={upper:.4f}, 异常值数量={count}",
        outliers,
    )
    print("异常检测结果已记录到历史（异常记录已保存）。")


def action_zscore(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段", numeric=True)
    raw_name = ask_text(f"新字段名（回车默认 {column}_zscore）: ", allow_empty=True)
    new_column = raw_name or None
    result = dp.zscore_normalize_column(df, column, new_column)
    target = new_column or f"{column}_zscore"
    threshold = ask_float("请输入Z-score异常阈值（绝对值超过该值视为异常）", default=3.0, minimum=0.0001)
    count = int((result[target].abs() > threshold).sum())
    state.update_current(
        result, "Z-score标准化",
        f"字段={column}, 新字段={target}, 阈值={threshold}, 超阈值记录数={count}",
    )
    print(f"Z-score标准化完成，新字段 {target}；|z| > {threshold} 的记录数：{count}")
    _print_current_preview(state, 5)


def action_outlier_handle(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段", numeric=True)
    detection = pick("检测方法", [("IQR（四分位距）", "iqr"), ("Z-score", "zscore")])
    default_threshold = 1.5 if detection == "iqr" else 3.0
    threshold_label = "IQR 倍数" if detection == "iqr" else "Z-score 阈值"
    threshold = ask_float(f"请输入{threshold_label}", default=default_threshold, minimum=0.0001)
    action = pick("异常值处理方式", OUTLIER_ACTION_OPTIONS)
    result, count = dp.handle_outliers(df, column, detection, action, threshold)
    state.update_current(
        result, "异常值处理",
        f"字段={column}, 检测={detection}, 阈值={threshold}, 处理={action}, 异常值数量={count}",
    )
    print(f"异常值处理完成，共识别异常值 {count} 个。")
    _print_current_preview(state, 5)


def run_clean(state):
    options = [
        ("缺失值统计（按字段/按记录）", "miss_stat"),
        ("缺失值处理（删除/填充）", "miss_handle"),
        ("IQR异常值检测", "iqr"),
        ("Z-score标准化", "zscore"),
        ("异常值处理（标记/截断/替换/删除）", "outlier"),
    ]
    handlers = {
        "miss_stat": action_missing_stats,
        "miss_handle": action_missing_handle,
        "iqr": action_iqr_detect,
        "zscore": action_zscore,
        "outlier": action_outlier_handle,
    }
    menu_loop("数据内容清洗", options, handlers, state)


# ---------------------------------------------------------------------------
# 统计分析
# ---------------------------------------------------------------------------

def action_descriptive(state):
    df = state.require_data()
    column = ask_column(df, "请选择要统计的字段")
    stats = an.get_descriptive_stats(df, column)
    if an.is_numerical_series(df[column]):
        table = pd.DataFrame({
            "指标": ["均值", "中位数", "标准差（样本）", "极差", "25%分位数", "75%分位数"],
            "数值": [
                stats["mean"], stats["median"], stats["std"], stats["range"],
                stats["quartiles"]["25%"], stats["quartiles"]["75%"],
            ],
        })
    else:
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [stats["frequencies"][k] for k in keys],
        })
        print(f"唯一值数量：{stats['unique_count']}")
        print(f"众数：{'、'.join(stats['mode'])}")
    _print_table(table)
    state.record("描述性统计", f"字段={column}", table)


def action_distribution(state):
    df = state.require_data()
    column = ask_column(df, "请选择数值字段", numeric=True)
    method = pick("分箱方式", BIN_METHOD_OPTIONS)
    bins = ask_int("请输入分箱数量", default=10, minimum=1, maximum=1000)
    table = an.frequency_distribution(df, column, bins, method)
    _print_table(table)
    state.record("频数分布", f"字段={column}, 分箱方式={method}, 分箱数={bins}", table)


def action_correlation(state):
    df = state.require_data()
    numeric_columns = [c for c in df.columns if an.is_numerical_series(df[c])]
    if len(numeric_columns) < 2:
        raise ValueError("数值型字段不足两个，无法计算相关系数")
    print("数值型字段：" + "、".join(str(c) for c in numeric_columns))
    columns = None
    if not ask_yes_no("是否使用全部数值型字段？", default=True):
        columns = ask_columns(df, "请输入数值型字段（逗号分隔）", numeric=True)
    method = pick("相关系数方法", CORR_METHOD_OPTIONS)
    matrix = an.correlation_matrix(df, columns, method)
    print(matrix.round(4).to_string())
    table = matrix.rename_axis("字段").reset_index()
    state.record("相关系数", f"方法={method}, 字段={list(matrix.columns)}", table)


def run_stats(state):
    options = [
        ("描述性统计（数值型/分类型）", "desc"),
        ("数据分布（数值字段频数分布）", "dist"),
        ("字段相关系数分析", "corr"),
    ]
    handlers = {
        "desc": action_descriptive,
        "dist": action_distribution,
        "corr": action_correlation,
    }
    menu_loop("统计分析", options, handlers, state)


# ---------------------------------------------------------------------------
# 数据拆分与导出
# ---------------------------------------------------------------------------

def action_export_workbook(state):
    df = state.require_data()
    column = ask_column(df, "请选择拆分字段（分类字段）")
    out_dir = _output_dir(state)
    default_name = "split_workbook.xlsx"
    name = ask_text(f"输出文件名（回车默认 {default_name}）: ", allow_empty=True) or default_name
    if not name.lower().endswith(".xlsx"):
        name += ".xlsx"
    path = os.path.join(out_dir, name)
    summary = ex.export_split_workbook(df, column, path, _resolve_formatter(state))
    _print_table(pd.DataFrame(summary))
    print(f"已导出到：{os.path.abspath(path)}")
    state.record("导出拆分Excel", f"字段={column}, 文件={path}, 工作表数={len(summary)}")


def action_export_excel_files(state):
    df = state.require_data()
    column = ask_column(df, "请选择拆分字段（分类字段）")
    out_dir = _output_dir(state)
    paths = ex.export_split_files(df, column, out_dir, _resolve_formatter(state))
    for path in paths:
        print(f"  已生成：{path}")
    state.record("导出多个Excel", f"字段={column}, 文件数={len(paths)}, 目录={out_dir}")


def action_export_csv_split(state):
    df = state.require_data()
    column = ask_column(df, "请选择拆分字段（分类字段）")
    encoding = pick("CSV编码", ENCODING_OPTIONS)
    sep = pick("CSV分隔符", CSV_SEP_OPTIONS)
    out_dir = _output_dir(state)
    paths = ex.export_split_csv(df, column, out_dir, encoding, sep, _resolve_formatter(state))
    for path in paths:
        print(f"  已生成：{path}")
    state.record("批量导出CSV（拆分）", f"字段={column}, 文件数={len(paths)}, 目录={out_dir}")


def action_export_csv_all(state):
    if not state.datasets:
        raise StateError("尚未导入任何工作表")
    encoding = pick("CSV编码", ENCODING_OPTIONS)
    sep = pick("CSV分隔符", CSV_SEP_OPTIONS)
    out_dir = _output_dir(state)
    paths = ex.export_datasets_csv(state.datasets, out_dir, encoding, sep, _resolve_formatter(state))
    for path in paths:
        print(f"  已生成：{path}")
    state.record("批量导出CSV（全部工作表）", f"工作表数={len(paths)}, 目录={out_dir}")


def run_export(state):
    options = [
        ("按字段拆分导出为单个Excel（多工作表）", "xl_one"),
        ("按字段拆分导出为多个独立Excel文件", "xl_many"),
        ("按字段拆分批量导出CSV（当前数据）", "csv_split"),
        ("批量导出CSV（全部已导入工作表）", "csv_all"),
    ]
    handlers = {
        "xl_one": action_export_workbook,
        "xl_many": action_export_excel_files,
        "csv_split": action_export_csv_split,
        "csv_all": action_export_csv_all,
    }
    menu_loop("数据拆分与导出", options, handlers, state)


# ---------------------------------------------------------------------------
# 历史记录
# ---------------------------------------------------------------------------

def action_view_history(state):
    if not state.history:
        print("暂无历史记录。")
        return
    print(f"{'编号':<6}{'时间':<22}{'操作':<22}{'详情'}")
    for entry in state.history:
        print(f"{entry['id']:<6}{entry['time']:<22}{entry['operation']:<22}{entry['detail']}")
        if entry.get("result_file"):
            print(f"{'':<6}结果文件：{entry['result_file']}")


def action_show_result(state):
    if not state.history:
        print("暂无历史记录。")
        return
    entry_id = ask_int("请输入历史记录编号", minimum=1)
    df = state.load_result(entry_id)
    print(f"记录 {entry_id} 的结果（前20行，共 {len(df)} 行）：")
    _print_table(df.head(20))


def action_load_result(state):
    if not state.history:
        print("暂无历史记录。")
        return
    entry_id = ask_int("请输入要加载为当前数据的历史记录编号", minimum=1)
    df = state.load_result(entry_id)
    state.update_current(df, "加载历史结果", f"来源记录编号={entry_id}", save_result=False)
    print(f"已将记录 {entry_id} 的结果加载为当前数据。")
    _print_current_preview(state, 5)


def action_snapshot(state):
    df = state.require_data()
    entry = state.record("保存当前结果", f"工作表={state.current_sheet}", df)
    print(f"已保存当前数据为历史结果，记录编号 {entry['id']}。")


def action_save_history(state):
    default = os.path.join(state.output_dir, "history.json")
    raw = input(f"历史记录保存路径（回车默认 {default}）: ").strip().strip('"')
    path = state.save_history(raw or default)
    print(f"历史记录已保存到：{os.path.abspath(path)}")


def action_restore_history(state):
    path = ask_path("请输入历史记录JSON文件路径: ", extensions=(".json",))
    count = state.load_history(path)
    print(f"已加载 {count} 条历史记录。")


def run_history(state):
    options = [
        ("查看历史记录列表", "view"),
        ("查看某条历史结果数据", "show"),
        ("加载历史结果为当前数据", "load"),
        ("保存当前数据为历史结果", "snap"),
        ("保存历史记录到JSON文件", "save"),
        ("从JSON文件加载历史记录", "restore"),
    ]
    handlers = {
        "view": action_view_history,
        "show": action_show_result,
        "load": action_load_result,
        "snap": action_snapshot,
        "save": action_save_history,
        "restore": action_restore_history,
    }
    menu_loop("历史记录", options, handlers, state)


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------

MODULES = {
    "import": run_import,
    "transform": run_transform,
    "clean": run_clean,
    "stats": run_stats,
    "export": run_export,
    "history": run_history,
}


def run():
    """程序主循环，支持功能间直接跳转。"""
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具")
    pending = None
    stack = []
    while True:
        try:
            if pending is None:
                key = choose("主菜单", MAIN_OPTIONS, back_label="退出程序")
                if key is None:
                    break
                pending = key
                stack = []
            MODULES[pending](state)
            pending = stack.pop() if stack else None
        except Navigate as nav:
            target = nav.target
            if target == "quit":
                break
            if target == "main":
                pending = None
                stack = []
            elif target == "history":
                if pending == "history":
                    print("当前已在历史记录菜单中。")
                    continue
                stack.append(pending)
                pending = "history"
            elif isinstance(target, tuple) and target[0] == "jump":
                index = target[1]
                if 1 <= index <= len(MAIN_OPTIONS):
                    pending = MAIN_OPTIONS[index - 1][1]
                    stack = []
                else:
                    print(f"无效的模块编号，请输入 1 到 {len(MAIN_OPTIONS)}。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号，程序结束。")
            break
    print("感谢使用，再见！")
