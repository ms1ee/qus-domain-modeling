"""命令行交互界面：菜单导航、输入校验与各功能调度。"""

import os
import re
import uuid
from datetime import datetime

import pandas as pd

import analysis
import data_processor as dp
import excel_io
import exporter
from history import OperationHistory

RESULTS_DIR = os.path.abspath("results")
DEFAULT_EXPORT_DIR = os.path.abspath("output")
DEFAULT_PREVIEW_ROWS = 5

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
    ("0", "退出程序"),
]

IMPORT_MENU = [
    ("1", "选择并导入 Excel 文件"),
    ("2", "切换当前工作表"),
    ("3", "查看数据元数据"),
    ("4", "数据预览"),
    ("0", "返回主菜单"),
]

FORMAT_MENU = [
    ("1", "行转列（按关键字段聚合）"),
    ("2", "列转行（按分隔符拆分）"),
    ("3", "枚举值替换"),
    ("4", "数值格式化"),
    ("5", "日期标准化"),
    ("6", "字符串处理"),
    ("7", "查看已配置的格式化规则"),
    ("8", "清空格式化规则"),
    ("0", "返回主菜单"),
]

CLEAN_MENU = [
    ("1", "缺失值统计"),
    ("2", "缺失值处理（删除/填充）"),
    ("3", "IQR 异常值检测与处理"),
    ("4", "Z-score 标准化与异常值处理"),
    ("0", "返回主菜单"),
]

STATS_MENU = [
    ("1", "描述性统计"),
    ("2", "数值字段频数分布"),
    ("3", "相关系数分析"),
    ("0", "返回主菜单"),
]

EXPORT_MENU = [
    ("1", "按字段拆分导出为多个 Excel 文件"),
    ("2", "批量导出 CSV"),
    ("0", "返回主菜单"),
]

HISTORY_MENU = [
    ("1", "查看历史记录列表"),
    ("2", "查看某条历史结果"),
    ("3", "加载历史结果为当前工作数据"),
    ("4", "保存当前工作数据为 CSV"),
    ("0", "返回主菜单"),
]

OUTLIER_CHOICES = [
    ("mark", "标记异常值（新增“字段_是否异常”列）"),
    ("clip", "截断至边界值"),
    ("null", "替换为缺失值"),
    ("none", "不处理"),
]


class ReturnToMain(Exception):
    """用户输入 q，返回主菜单。"""


class JumpTo(Exception):
    """用户输入 #编号，直接跳转到主菜单对应功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class AppState:
    """会话状态：会话信息、已导入工作簿、当前工作数据、格式化规则与历史记录。"""

    def __init__(self):
        self.session_id = uuid.uuid4().hex[:8]
        self.started_at = datetime.now()
        self.history = OperationHistory(RESULTS_DIR, self.session_id)
        self.workbook_path = None
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.format_rules = []
        self.preview_rows = DEFAULT_PREVIEW_ROWS


# ---------------------------------------------------------------- 输入辅助

def ask_text(prompt, default=None, allow_empty=False):
    while True:
        hint = f"（默认：{default}）" if default not in (None, "") else ""
        raw = input(f"{prompt}{hint}: ").strip()
        if raw.lower() == "q":
            raise ReturnToMain()
        match = re.fullmatch(r"#([1-6])", raw)
        if match:
            raise JumpTo(match.group(1))
        if raw == "":
            if default is not None:
                return str(default)
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_path(prompt, default=None):
    raw = ask_text(prompt, default=default)
    return raw.strip().strip('"').strip("'")


def ask_int(prompt, minimum, maximum, default=None):
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = int(raw)
        except ValueError:
            print(f"请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"数值超出范围，请输入 {minimum} 到 {maximum} 之间的整数。")


def ask_float(prompt, minimum, maximum, default=None):
    while True:
        raw = ask_text(prompt, default=default)
        try:
            value = float(raw)
        except ValueError:
            print(f"请输入 {minimum} 到 {maximum} 之间的数字。")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"数值超出范围，请输入 {minimum} 到 {maximum} 之间的数字。")


def ask_yes_no(prompt, default=False):
    default_text = "y" if default else "n"
    while True:
        raw = ask_text(f"{prompt} (y/n)", default=default_text).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_choice(prompt, options, default=None):
    """options 为 [(值, 说明), ...]，返回所选值。"""
    for idx, (_, label) in enumerate(options, 1):
        print(f"  {idx}. {label}")
    values = [value for value, _ in options]
    while True:
        raw = ask_text(prompt, default=default)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        if raw in values:
            return raw
        print("无效选项，请输入列表中的编号或名称。")


def ask_column(df, prompt, numeric_only=False):
    columns = list(df.columns)
    names = [str(c) for c in columns]
    print("可用字段：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    while True:
        raw = ask_text(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            column = columns[int(raw) - 1]
        elif raw in names:
            column = columns[names.index(raw)]
        else:
            print("字段不存在，请输入字段编号或字段名。")
            continue
        if numeric_only and not dp.is_numeric_like(df[column]):
            print("该字段不是数值字段，请重新选择。")
            continue
        return column


def menu_choice(items):
    for key, label in items:
        print(f"  {key}. {label}")
    keys = [key for key, _ in items]
    while True:
        raw = ask_text("请选择功能编号")
        if raw in keys:
            return raw
        print("无效的选项，请输入菜单中的编号。")


def print_title(text):
    print("\n" + "=" * 50)
    print(f" {text}")
    print("=" * 50)


def print_table(frame):
    print(frame.to_string(index=False))


def _fmt_number(value):
    if value is None or pd.isna(value):
        return "N/A"
    return f"{value:.4f}"


def _error_text(exc):
    return str(exc.args[0]) if exc.args else str(exc)


def require_data(state):
    if state.df is None:
        raise ValueError("尚未导入数据，请先在“数据导入”中导入工作表。")


def require_loaded(state):
    if not state.sheets:
        raise ValueError("请先导入 Excel 文件。")


def run_action(func, state):
    """执行功能操作；输入校验与处理错误以中文提示，不退出当前子菜单。"""
    try:
        func(state)
    except (ReturnToMain, JumpTo, EOFError):
        raise
    except (ValueError, KeyError) as exc:
        print(f"操作失败：{_error_text(exc)}")
    except Exception as exc:
        print(f"操作失败：{exc}")


def _show_and_apply(state, result, op_name, summary):
    print(f"结果共 {len(result)} 行、{len(result.columns)} 列，预览：")
    print_table(result.head(DEFAULT_PREVIEW_ROWS))
    if ask_yes_no("是否将结果设为当前工作数据", default=True):
        state.df = result
        state.history.add(op_name, summary, result)
        print("已应用到当前工作数据。")
    else:
        print("已取消，未修改当前工作数据。")


def _add_rule(state, rule):
    """校验并添加格式化规则。规则在导出时统一应用。"""
    preview = dp.apply_formatting_rules(state.df.head(50), state.format_rules + [rule])
    state.format_rules.append(rule)
    description = dp.describe_rule(rule)
    print(f"已添加格式化规则：{description}")
    print("格式化效果预览：")
    print_table(preview.head(DEFAULT_PREVIEW_ROWS))
    state.history.add("格式化规则", description)


def _make_formatter(state, options):
    if not options.apply_formatting:
        return None
    rules = list(state.format_rules)
    return lambda sub: dp.apply_formatting_rules(sub, rules)


def _ask_export_options(state, csv_delimiter=","):
    apply_formatting = False
    if state.format_rules:
        apply_formatting = ask_yes_no(f"是否应用已配置的 {len(state.format_rules)} 条格式化规则", default=True)
    else:
        print("提示：当前未配置格式化规则，导出时不会进行格式化。")
    encoding = ask_choice(
        "请选择文件编码",
        [("utf-8-sig", "UTF-8（带 BOM，便于 Excel 识别）"), ("utf-8", "UTF-8"), ("gbk", "GBK")],
        default="utf-8-sig",
    )
    return exporter.ExportOptions(apply_formatting=apply_formatting, encoding=encoding,
                                  csv_delimiter=csv_delimiter)


def _parse_index_list(raw, count, label):
    selected = []
    for part in re.split(r"[,，\s]+", raw.strip()):
        if not part:
            continue
        if not part.isdigit() or not 1 <= int(part) <= count:
            raise ValueError(f"无效的{label}编号：{part}")
        if int(part) not in selected:
            selected.append(int(part))
    if not selected:
        raise ValueError(f"请至少选择一个{label}。")
    return selected


# ---------------------------------------------------------------- 1. 数据导入

def import_workbook(state):
    path = ask_path("请输入 Excel 文件路径（.xlsx/.xls）")
    excel_io.validate_excel_path(path)
    names = excel_io.list_worksheets(path)
    print(f"检测到 {len(names)} 个工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    raw = ask_text("请输入要导入的工作表编号（多个用逗号分隔，输入 all 批量导入全部）")
    if raw.lower() == "all":
        selected = names
    else:
        selected = [names[i - 1] for i in _parse_index_list(raw, len(names), "工作表")]
    sheets = excel_io.read_worksheets(path, selected)
    state.workbook_path = os.path.abspath(path)
    state.sheets = sheets
    state.current_sheet = selected[0]
    state.df = sheets[selected[0]].copy()
    state.format_rules = []
    state.history.add("数据导入", f"导入 {os.path.basename(path)}，工作表：{', '.join(selected)}")
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{state.current_sheet}"
          f"（{len(state.df)} 行 × {len(state.df.columns)} 列）")


def switch_sheet(state):
    require_loaded(state)
    names = list(state.sheets)
    print("已导入的工作表：")
    for idx, name in enumerate(names, 1):
        print(f"  {idx}. {name}")
    idx = ask_int("请输入工作表编号", 1, len(names))
    state.current_sheet = names[idx - 1]
    state.df = state.sheets[state.current_sheet].copy()
    print(f"当前工作表已切换为：{state.current_sheet}（注意：工作数据已重置为原始数据）")


def show_metadata(state):
    require_data(state)
    meta = excel_io.get_metadata(state.df)
    display = meta.copy()
    display["缺失率"] = display["缺失率"].map(lambda v: f"{v:.2%}")
    print(f"当前工作表：{state.current_sheet}  行数：{len(state.df)}  列数：{len(state.df.columns)}")
    print_table(display)


def preview_data(state):
    require_data(state)
    n = ask_int("请输入预览行数", 1, 1000, default=state.preview_rows)
    state.preview_rows = n
    print_table(state.df.head(n))


def section_import(state):
    while True:
        print_title("数据导入")
        choice = menu_choice(IMPORT_MENU)
        if choice == "0":
            return
        handler = {"1": import_workbook, "2": switch_sheet,
                   "3": show_metadata, "4": preview_data}[choice]
        run_action(handler, state)


# ---------------------------------------------------------------- 2. 数据格式操作

def row_to_column_action(state):
    require_data(state)
    key = ask_column(state.df, "请选择聚合关键字段（编号或名称）")
    value = ask_column(state.df, "请选择值字段（编号或名称）")
    connector = ask_text("请输入值之间的连接符", default=",", allow_empty=True)
    prefix = ask_text("请输入前缀文本", default="", allow_empty=True)
    suffix = ask_text("请输入后缀文本", default="", allow_empty=True)
    result = dp.row_to_column(state.df, key, value, connector, prefix, suffix)
    _show_and_apply(state, result, "行转列", f"关键字段={key}，值字段={value}")


def column_to_row_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择需要拆分的字段（编号或名称）")
    delimiter = ask_choice(
        "请选择分隔符",
        [("auto", "自动识别（逗号/分号/空格/Tab）"), ("comma", "逗号 ,"),
         ("semicolon", "分号 ;"), ("space", "空格"), ("tab", "制表符")],
        default="auto",
    )
    connector = ask_text("请输入合并连接符（留空则不生成合并列）", default="", allow_empty=True) or None
    prefix = ask_text("请输入前缀文本", default="", allow_empty=True)
    suffix = ask_text("请输入后缀文本", default="", allow_empty=True)
    quote = ask_choice(
        "请选择文本标记方式",
        [("none", "不标记"), ("double", '双引号 "..."'), ("single", "单引号 '...'"),
         ("backtick", "反引号 `...`"), ("minimal", "按需标记（含特殊字符时加双引号）")],
        default="none",
    )
    result = dp.column_to_row(state.df, column, delimiter, connector, prefix, suffix, quote)
    _show_and_apply(state, result, "列转行", f"字段={column}，分隔符={delimiter}，标记={quote}")


def _input_manual_mapping():
    mapping = {}
    print("请逐行输入映射关系，格式“原值=新值”，直接回车结束：")
    while True:
        line = ask_text("映射", default="", allow_empty=True)
        if line == "":
            break
        if "=" not in line:
            print("格式错误，请使用“原值=新值”格式。")
            continue
        old, new = line.split("=", 1)
        mapping[old.strip()] = new.strip()
    if not mapping:
        raise ValueError("未输入任何映射关系。")
    return mapping


def enum_replace_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择需要替换的字段（编号或名称）")
    source = ask_choice(
        "请选择映射来源",
        [("file", "从映射文件读取（首行为表头，第1列原值，第2列新值）"), ("manual", "手动输入映射关系")],
        default="file",
    )
    if source == "file":
        mapping = dp.load_mapping_table(ask_path("请输入映射文件路径"))
    else:
        mapping = _input_manual_mapping()
    _add_rule(state, {"type": "enum", "column": column, "mapping": mapping})


def numeric_format_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择数值字段（编号或名称）", numeric_only=True)
    mode = ask_choice(
        "请选择格式类型",
        [("decimal", "小数位数（保留指定位数）"), ("percent", "百分比（×100 并附加 %）"),
         ("scientific", "科学计数法")],
        default="decimal",
    )
    decimals = ask_int("请输入小数位数", 0, 10, default=2)
    _add_rule(state, {"type": "numeric", "column": column, "decimals": decimals, "mode": mode})


def date_format_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择日期字段（编号或名称）")
    choice = ask_choice(
        "请选择日期格式",
        [("ISO", "ISO 8601（YYYY-MM-DD）"), ("custom", "自定义格式（strftime 语法）")],
        default="ISO",
    )
    if choice == "custom":
        date_format = ask_text("请输入日期格式（如 %Y/%m/%d、%d-%b-%Y）")
    else:
        date_format = "ISO"
    _add_rule(state, {"type": "date", "column": column, "date_format": date_format})


def string_format_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择字符串字段（编号或名称）")
    case = ask_choice(
        "请选择大小写转换方式",
        [("none", "不转换"), ("upper", "全部大写"), ("lower", "全部小写"), ("title", "首字母大写")],
        default="none",
    )
    remove_spaces = ask_yes_no("是否删除所有空白字符（空格/制表符/换行）", default=False)
    filter_special = ask_yes_no("是否过滤特殊字符（仅保留文字、数字、下划线与空白）", default=False)
    _add_rule(state, {"type": "string", "column": column, "case": case,
                      "remove_spaces": remove_spaces, "filter_special": filter_special})


def show_rules(state):
    if not state.format_rules:
        print("当前没有已配置的格式化规则。")
        return
    print("已配置的格式化规则（导出时按顺序应用）：")
    for idx, rule in enumerate(state.format_rules, 1):
        print(f"  {idx}. {dp.describe_rule(rule)}")


def clear_rules(state):
    if not state.format_rules:
        print("当前没有需要清空的格式化规则。")
        return
    if ask_yes_no("确认清空全部格式化规则", default=False):
        state.format_rules = []
        print("格式化规则已清空。")


def section_format(state):
    while True:
        print_title("数据格式操作")
        choice = menu_choice(FORMAT_MENU)
        if choice == "0":
            return
        handler = {
            "1": row_to_column_action,
            "2": column_to_row_action,
            "3": enum_replace_action,
            "4": numeric_format_action,
            "5": date_format_action,
            "6": string_format_action,
            "7": show_rules,
            "8": clear_rules,
        }[choice]
        run_action(handler, state)


# ---------------------------------------------------------------- 3. 数据内容清洗

def missing_stats_action(state):
    require_data(state)
    stats = dp.missing_statistics(state.df)
    print(f"总记录数：{stats['total_records']}，含缺失值的记录数：{stats['records_with_missing']}"
          f"（占比 {stats['record_missing_rate']:.2%}）")
    fields = stats["fields"].copy()
    fields["缺失率"] = fields["缺失率"].map(lambda v: f"{v:.2%}")
    print_table(fields)


def missing_handle_action(state):
    require_data(state)
    strategy = ask_choice("请选择处理策略", [("delete", "删除缺失记录"), ("fill", "填充缺失值")], default="fill")
    before = int(state.df.isna().sum().sum())
    if strategy == "delete":
        scope = ask_yes_no("是否仅依据所选字段判断缺失（否则依据全部字段）", default=True)
        column = ask_column(state.df, "请选择字段（编号或名称）") if scope else None
        result = dp.handle_missing_values_delete(state.df, column)
        summary = f"删除缺失记录，依据字段={column or '全部字段'}"
    else:
        column = ask_column(state.df, "请选择需要填充的字段（编号或名称）")
        method = ask_choice(
            "请选择填充方式",
            [("mean", "均值（数值字段）"), ("median", "中位数（数值字段）"), ("mode", "众数"),
             ("zero", "0（数值字段）"), ("ffill", "前向填充"), ("bfill", "后向填充"),
             ("constant", "自定义常数")],
            default="mode",
        )
        if method == "constant":
            value = ask_text("请输入填充常数")
            result = dp.handle_missing_values_constant(state.df, column, value)
        else:
            result = dp.handle_missing_values_fill(state.df, column, method)
        summary = f"填充缺失值，字段={column}，方式={method}"
    after = int(result.isna().sum().sum())
    print(f"处理前缺失单元格：{before}，处理后：{after}")
    _show_and_apply(state, result, "缺失值处理", summary)


def iqr_outlier_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择数值字段（编号或名称）", numeric_only=True)
    lower, upper = analysis.iqr_bounds(state.df, column)
    mask = analysis.outlier_mask_iqr(state.df, column)
    count = int(mask.sum())
    total = len(state.df)
    print(f"IQR 边界：[{lower:.4f}, {upper:.4f}]，异常值数量：{count}"
          f"（{(count / total if total else 0):.2%}）")
    if count:
        print("异常值示例（最多 10 行）：")
        print_table(analysis.detect_outliers_iqr(state.df, column).head(10))
    action = ask_choice("请选择异常值处理方式", OUTLIER_CHOICES, default="mark")
    if action == "none":
        print("未做任何修改。")
        return
    result = dp.handle_outliers(state.df, column, mask, action, lower, upper)
    _show_and_apply(state, result, "异常值处理", f"IQR 字段={column}，方式={action}")


def zscore_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择数值字段（编号或名称）", numeric_only=True)
    threshold = ask_float("请输入 Z-score 阈值（建议 2~3）", 0.1, 10.0, default=3.0)
    mean, std = analysis.zscore_stats(state.df, column)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为 0 或无法计算，无法进行 Z-score 处理。")
    mask = analysis.zscore_outlier_mask(state.df, column, threshold)
    count = int(mask.sum())
    print(f"均值={mean:.4f}，样本标准差={std:.4f}，阈值=±{threshold}，异常值数量：{count}")
    lower = mean - threshold * std
    upper = mean + threshold * std
    result = state.df
    if ask_yes_no("是否新增 Z-score 标准化列（列名为“字段_zscore”）", default=True):
        result = dp.add_zscore_column(result, column)
    action = ask_choice("请选择异常值处理方式", OUTLIER_CHOICES, default="mark")
    if action != "none":
        result = dp.handle_outliers(result, column, mask, action, lower, upper)
    if result is state.df:
        print("未做任何修改。")
        return
    _show_and_apply(state, result, "Z-score 处理", f"字段={column}，阈值={threshold}，方式={action}")


def section_clean(state):
    while True:
        print_title("数据内容清洗")
        choice = menu_choice(CLEAN_MENU)
        if choice == "0":
            return
        handler = {"1": missing_stats_action, "2": missing_handle_action,
                   "3": iqr_outlier_action, "4": zscore_action}[choice]
        run_action(handler, state)


# ---------------------------------------------------------------- 4. 统计分析

def descriptive_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择需要统计的字段（编号或名称）")
    stats = analysis.get_descriptive_stats(state.df, column)
    if "quartiles" in stats:
        rows = [
            ("均值", stats["mean"]),
            ("中位数", stats["median"]),
            ("标准差（样本，ddof=1）", stats["std"]),
            ("极差", stats["range"]),
            ("第一四分位数 Q1 (25%)", stats["quartiles"]["25%"]),
            ("第三四分位数 Q3 (75%)", stats["quartiles"]["75%"]),
        ]
        table = pd.DataFrame([(name, _fmt_number(v)) for name, v in rows], columns=["指标", "数值"])
        print(f"\n字段 [{column}] 数值型描述统计：")
        print_table(table)
    else:
        counts = stats["counts"]
        frequencies = stats["frequencies"]
        table = pd.DataFrame({
            "取值": list(counts.keys()),
            "频数": list(counts.values()),
            "频率": [f"{frequencies[k]:.2%}" for k in counts],
        })
        print(f"\n字段 [{column}] 分类型描述统计：")
        print_table(table)
        print(f"众数：{', '.join(stats['mode']) or '无'}")
        print(f"唯一值数量：{stats['unique_count']}")
    state.history.add("描述性统计", f"字段={column}")


def distribution_action(state):
    require_data(state)
    column = ask_column(state.df, "请选择数值字段（编号或名称）", numeric_only=True)
    method = ask_choice("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")], default="width")
    bins = ask_int("请输入分箱数量", 1, 200, default=10)
    table = analysis.frequency_distribution(state.df, column, bins, method)
    display = table.copy()
    display["频率"] = display["频率"].map(lambda v: f"{v:.2%}")
    print_table(display)
    state.history.add("频数分布", f"字段={column}，方式={method}，分箱数={bins}", table)


def correlation_action(state):
    require_data(state)
    numeric_cols = [c for c in state.df.columns if dp.is_numeric_like(state.df[c])]
    if len(numeric_cols) < 2:
        raise ValueError("数值字段不足两个，无法进行相关分析。")
    method = ask_choice("请选择相关系数方法",
                        [("pearson", "Pearson（线性相关）"), ("spearman", "Spearman（秩相关）")],
                        default="pearson")
    print("可选数值字段：")
    for idx, name in enumerate(numeric_cols, 1):
        print(f"  {idx}. {name}")
    raw = ask_text("请输入参与分析的字段编号（逗号分隔，直接回车表示全部）", default="", allow_empty=True)
    if raw.strip() == "":
        selected = numeric_cols
    else:
        selected = [numeric_cols[i - 1] for i in _parse_index_list(raw, len(numeric_cols), "字段")]
        if len(selected) < 2:
            raise ValueError("至少选择两个字段。")
    matrix = analysis.correlation_matrix(state.df, selected, method).round(4)
    table = matrix.reset_index().rename(columns={"index": "字段"})
    print_table(table)
    state.history.add("相关系数分析", f"方法={method}，字段={', '.join(map(str, selected))}", table)


def section_stats(state):
    while True:
        print_title("统计分析")
        choice = menu_choice(STATS_MENU)
        if choice == "0":
            return
        handler = {"1": descriptive_action, "2": distribution_action,
                   "3": correlation_action}[choice]
        run_action(handler, state)


# ---------------------------------------------------------------- 5. 数据拆分与导出

def export_excel_action(state):
    require_data(state)
    field = ask_column(state.df, "请选择拆分字段（编号或名称）")
    partitions = exporter.build_partitions(state.df, field)
    if len(partitions) > 100 and not ask_yes_no(f"将生成 {len(partitions)} 个文件，是否继续", default=False):
        print("已取消导出。")
        return
    rows = []
    for part in partitions:
        status = "是" if part.is_valid_name else f"否（{part.reason}，已修正）"
        rows.append((part.category, part.row_count, part.sheet_name, status))
    print("拆分预览：")
    print_table(pd.DataFrame(rows, columns=["取值", "行数", "工作表名", "原名称合法"]))
    directory = ask_path("请输入导出目录", default=DEFAULT_EXPORT_DIR)
    options = _ask_export_options(state)
    formatter = _make_formatter(state, options)
    result = exporter.export_split_excel(state.df, field, directory, options, formatter)
    print("导出完成：")
    for part in result:
        print(f"  {part.category} -> {part.export_path}（工作表：{part.sheet_name}）")
    state.history.add("拆分导出Excel", f"字段={field}，文件数={len(result)}", saved_path=os.path.abspath(directory))


def export_csv_action(state):
    require_data(state)
    split = ask_yes_no("是否按字段拆分导出（否则导出整个工作表为一个 CSV）", default=True)
    field = ask_column(state.df, "请选择拆分字段（编号或名称）") if split else None
    delimiter_key = ask_choice("请选择 CSV 分隔符",
                               [("comma", "逗号 ,"), ("semicolon", "分号 ;"), ("tab", "制表符")],
                               default="comma")
    delimiter = {"comma": ",", "semicolon": ";", "tab": "\t"}[delimiter_key]
    directory = ask_path("请输入导出目录", default=DEFAULT_EXPORT_DIR)
    options = _ask_export_options(state, csv_delimiter=delimiter)
    formatter = _make_formatter(state, options)
    files = exporter.export_csv_batch(state.df, field, directory, options, formatter)
    print("导出完成：")
    for path in files:
        print(f"  {path}")
    state.history.add("批量导出CSV", f"字段={field or '整表'}，文件数={len(files)}",
                      saved_path=os.path.abspath(directory))


def section_export(state):
    while True:
        print_title("数据拆分与导出")
        choice = menu_choice(EXPORT_MENU)
        if choice == "0":
            return
        handler = {"1": export_excel_action, "2": export_csv_action}[choice]
        run_action(handler, state)


# ---------------------------------------------------------------- 6. 历史记录

def _require_entries(state):
    if not state.history.entries:
        raise ValueError("暂无历史记录。")


def show_history(state):
    _require_entries(state)
    for idx, entry in enumerate(state.history.entries, 1):
        line = f"{idx:>3}. [{entry.get('timestamp')}] {entry.get('operation_type')} - {entry.get('summary')}"
        if entry.get("saved_path"):
            line += f" | 结果：{entry['saved_path']}"
        print(line)


def view_history_result(state):
    _require_entries(state)
    idx = ask_int("请输入历史记录编号", 1, len(state.history.entries))
    df = state.history.load_result(idx)
    print(f"第 {idx} 条记录结果：{len(df)} 行 × {len(df.columns)} 列（前 20 行）")
    print_table(df.head(20))


def load_history_result(state):
    _require_entries(state)
    idx = ask_int("请输入要加载的历史记录编号", 1, len(state.history.entries))
    df = state.history.load_result(idx)
    state.df = df
    state.history.add("加载历史结果", f"加载第 {idx} 条记录为当前工作数据")
    print(f"已加载为当前工作数据：{len(df)} 行 × {len(df.columns)} 列")


def save_current_result(state):
    require_data(state)
    default_path = os.path.join(DEFAULT_EXPORT_DIR, "result.csv")
    path = ask_path("请输入保存路径（CSV 文件）", default=default_path)
    if not path.lower().endswith(".csv"):
        path += ".csv"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    state.df.to_csv(path, index=False, encoding="utf-8-sig")
    state.history.add("保存结果", f"保存当前工作数据到 {os.path.basename(path)}",
                      saved_path=os.path.abspath(path))
    print(f"已保存：{os.path.abspath(path)}")


def section_history(state):
    while True:
        print_title("历史记录")
        choice = menu_choice(HISTORY_MENU)
        if choice == "0":
            return
        handler = {"1": show_history, "2": view_history_result,
                   "3": load_history_result, "4": save_current_result}[choice]
        run_action(handler, state)


# ---------------------------------------------------------------- 主程序

SECTION_HANDLERS = {
    "1": section_import,
    "2": section_format,
    "3": section_clean,
    "4": section_stats,
    "5": section_export,
    "6": section_history,
}


def main():
    state = AppState()
    print("欢迎使用命令行数据预处理与分析工具。")
    print(f"会话 {state.session_id} 开始于 {state.started_at:%Y-%m-%d %H:%M:%S}")
    print("提示：输入 q 返回主菜单；在任意菜单输入 #编号（如 #3）可直接切换到对应功能。")
    pending = None
    try:
        while True:
            if pending is not None:
                choice, pending = pending, None
            else:
                print_title("主菜单")
                try:
                    choice = menu_choice(MAIN_MENU)
                except ReturnToMain:
                    choice = "0"
                except JumpTo as jump:
                    choice = jump.target
            if choice == "0":
                break
            handler = SECTION_HANDLERS.get(choice)
            if handler is None:
                print("无效的选项。")
                continue
            try:
                handler(state)
            except ReturnToMain:
                continue
            except JumpTo as jump:
                pending = jump.target
    except (EOFError, KeyboardInterrupt):
        print("\n输入结束，程序退出。")
    print("感谢使用，再见！")
