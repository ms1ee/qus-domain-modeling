"""命令行交互应用：菜单调度、会话状态与各功能模块的交互流程。"""

import os

from . import analysis as an
from . import data_processor as dp
from . import exporter as ex
from .data_loader import SUPPORTED_EXTENSIONS, get_metadata, list_sheet_names, load_sheets, preview
from .history import HistoryManager
from .utils import (
    ask,
    ask_choice,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
)

OUTPUT_DIR = "output"

DELIMITER_OPTIONS = {
    "1": (",", "逗号 ,"),
    "2": (";", "分号 ;"),
    "3": ("\t", "制表符"),
    "4": (" ", "空格"),
    "5": ("|", "竖线 |"),
}
QUOTE_OPTIONS = {"1": ("none", "无标记"), "2": ("single", "单引号 '"), "3": ("double", '双引号 "')}
NUMBER_OPTIONS = {"1": ("fixed", "普通小数"), "2": ("percent", "百分比"), "3": ("scientific", "科学计数法")}
DATE_OPTIONS = {"1": ("date", "ISO 8601 日期 YYYY-MM-DD"), "2": ("datetime", "ISO 8601 日期时间 YYYY-MM-DDTHH:MM:SS")}
STRING_OPTIONS = {
    "1": ("upper", "转大写"),
    "2": ("lower", "转小写"),
    "3": ("title", "首字母大写"),
    "4": ("strip", "去除所有空白"),
    "5": ("filter", "过滤特殊字符"),
}
FILL_OPTIONS = {"1": ("mean", "均值"), "2": ("median", "中位数"), "3": ("mode", "众数"), "4": ("custom", "自定义值")}
OUTLIER_METHOD_OPTIONS = {"1": ("iqr", "IQR 四分位距法"), "2": ("zscore", "Z-score 法")}
OUTLIER_ACTION_OPTIONS = {
    "1": ("mark", "仅标记（新增标记列）"),
    "2": ("nan", "替换为空值"),
    "3": ("median", "替换为中位数"),
    "4": ("clip", "截断至边界"),
}
BIN_OPTIONS = {"1": ("width", "等宽分箱"), "2": ("freq", "等频分箱")}
CORR_OPTIONS = {"1": ("pearson", "Pearson"), "2": ("spearman", "Spearman")}
SCOPE_OPTIONS = {"1": ("current", "当前工作表"), "2": ("all", "所有已导入工作表"), "3": ("split", "按字段拆分后的各组")}


class Session:
    """会话状态：数据源、工作表、当前数据、导出格式规则与历史记录。"""

    def __init__(self):
        self.source_path = None
        self.sheets = {}
        self.active = None
        self.format_rules = []
        self.preview_rows = 10
        self.history = HistoryManager(OUTPUT_DIR)

    @property
    def df(self):
        return self.sheets.get(self.active) if self.active is not None else None

    def set_df(self, df):
        if self.active is None:
            raise ValueError("尚未导入数据，请先执行“数据导入”。")
        self.sheets[self.active] = df


def _need_data(session):
    if session.df is None:
        raise ValueError("尚未导入数据，请先执行“数据导入”。")


def _pick(options, prompt, default=None):
    key = ask_choice(prompt, {k: v[1] for k, v in options.items()}, default)
    return options[key][0]


def _print_df(df, limit=50):
    if df.empty:
        print("（无数据）")
        return
    print(df.head(limit).to_string(index=False))
    if len(df) > limit:
        print(f"... 仅显示前 {limit} 行，共 {len(df)} 行。")


def _apply_or_store(session, rule):
    """格式规则：立即应用到当前数据，或仅保存为导出时使用的规则。"""
    _need_data(session)
    if ask_yes_no("是否立即应用到当前工作表？（否则仅保存为导出格式规则）", default=True):
        session.set_df(dp.apply_format_rules(session.df, [rule]))
        session.history.record("格式操作", dp.describe_rule(rule))
        print("已应用到当前工作表。")
    else:
        session.format_rules.append(rule)
        print("已保存为导出格式规则。")


def _export_formatter(session):
    if session.format_rules and ask_yes_no("导出前是否应用已配置的格式规则？", default=True):
        rules = list(session.format_rules)
        return lambda d: dp.apply_format_rules(d, rules)
    return None


def ask_file_path(prompt):
    while True:
        raw = ask(prompt).strip('"').strip("'")
        if not raw:
            print("输入不能为空。")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        if os.path.splitext(raw)[1].lower() not in SUPPORTED_EXTENSIONS:
            print("仅支持 .xlsx 或 .xls 格式的文件。")
            continue
        return raw


# ============================================================ 数据导入

def act_import(session):
    path = ask_file_path("请输入 Excel 文件路径（.xlsx/.xls）: ")
    names = list_sheet_names(path)
    print(f"共识别到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    mode = ask_choice("请选择导入方式：", {"1": "选择单个工作表", "2": "批量导入全部工作表"}, default="1")
    if mode == "1":
        index = ask_int("请输入工作表编号", min_value=1, max_value=len(names))
        selected = [names[index - 1]]
    else:
        selected = names
    session.sheets = load_sheets(path, selected)
    session.source_path = path
    session.active = selected[0]
    session.history.record("数据导入", f"文件 {os.path.basename(path)}，工作表 {', '.join(selected)}")
    print(f"导入成功，当前工作表：{session.active}，"
          f"共 {len(session.df)} 行、{session.df.shape[1]} 列。")


def act_switch_sheet(session):
    if len(session.sheets) <= 1:
        raise ValueError("当前只有一个工作表，无需切换。")
    names = list(session.sheets)
    print("可用工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    index = ask_int("请输入要切换的工作表编号", min_value=1, max_value=len(names))
    session.active = names[index - 1]
    print(f"当前工作表已切换为：{session.active}")


def act_metadata(session):
    _need_data(session)
    df = session.df
    meta = get_metadata(df)
    _print_df(meta, 500)
    stats = dp.missing_summary_by_record(df)
    print("按记录统计的缺失情况：")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    session.history.record("元数据查看", f"字段数 {df.shape[1]}，记录数 {len(df)}")


def act_preview(session):
    _need_data(session)
    print(preview(session.df, session.preview_rows).to_string())
    print(f"（预览前 {session.preview_rows} 行，共 {len(session.df)} 行）")


def act_set_preview_rows(session):
    session.preview_rows = ask_int("请输入预览行数", default=session.preview_rows, min_value=1, max_value=10000)
    print(f"预览行数已设置为 {session.preview_rows}。")


# ============================================================ 数据格式操作

def act_rows_to_columns(session):
    _need_data(session)
    df = session.df
    key = ask_columns(df, "请选择聚合关键字段（单选）：", single=True)[0]
    value = ask_columns(df, "请选择需要合并的值字段（单选）：", single=True)[0]
    delimiter = _pick(DELIMITER_OPTIONS, "请选择分隔符：", default="1")
    connector = ask_text("请输入中间连接符（可留空）")
    prefix = ask_text("请输入前缀文本（可留空）")
    suffix = ask_text("请输入后缀文本（可留空）")
    result = dp.rows_to_column(df, key, value, delimiter, connector, prefix, suffix)
    _print_df(result)
    session.history.record("行转列", f"关键字段 {key}，值字段 {value}，分隔符 {delimiter!r}", result)
    if ask_yes_no("是否用转换结果替换当前工作表？"):
        session.set_df(result)
        print("已替换当前工作表。")


def act_columns_to_rows(session):
    _need_data(session)
    df = session.df
    columns = ask_columns(df, "请选择需要逐行合并的字段（多选，合并顺序即选择顺序）：", allow_all=True)
    quote = _pick(QUOTE_OPTIONS, "请选择文本标记方式：", default="1")
    connector = ask_text("请输入中间连接符（可留空）")
    prefix = ask_text("请输入前缀文本（可留空）")
    suffix = ask_text("请输入后缀文本（可留空）")
    result = dp.columns_to_rows(df, columns, connector, prefix, suffix, quote)
    _print_df(result)
    session.history.record("列转行", f"字段 {', '.join(map(str, columns))}，标记 {quote}", result)


def act_enum_replace(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择需要替换枚举值的字段（单选）：", single=True)[0]
    text = ask_text("请输入映射（格式：原值=新值，多组用分号分隔）")
    if text == "":
        raise ValueError("映射规则不能为空。")
    mapping = dp.parse_mapping(text)
    _apply_or_store(session, {"kind": "enum", "column": column, "mapping": mapping})


def act_number_format(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择数值型字段（单选）：", numeric_only=True, single=True)[0]
    decimals = ask_int("请输入小数位数", default=2, min_value=0, max_value=15)
    mode = _pick(NUMBER_OPTIONS, "请选择数值格式：", default="1")
    _apply_or_store(session, {"kind": "number", "column": column, "decimals": decimals, "mode": mode})


def act_date_standardize(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择日期字段（单选）：", single=True)[0]
    date_format = _pick(DATE_OPTIONS, "请选择日期输出格式：", default="1")
    _apply_or_store(session, {"kind": "date", "column": column, "date_format": date_format})


def act_string_process(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择文本字段（单选）：", single=True)[0]
    mode = _pick(STRING_OPTIONS, "请选择字符串处理方式：", default="1")
    _apply_or_store(session, {"kind": "string", "column": column, "mode": mode})


def act_show_rules(session):
    if not session.format_rules:
        print("当前没有已保存的导出格式规则。")
        return
    for i, rule in enumerate(session.format_rules, 1):
        print(f"  {i}. {dp.describe_rule(rule)}")


def act_clear_rules(session):
    session.format_rules = []
    print("已清空导出格式规则。")


# ============================================================ 数据内容清洗

def act_missing_stats(session):
    _need_data(session)
    stats = dp.missing_summary_by_record(session.df)
    for key, value in stats.items():
        print(f"  {key}: {value}")
    session.history.record("缺失值统计", f"含缺失值记录 {stats['含缺失值记录数']} 条")


def act_drop_missing(session):
    _need_data(session)
    df = session.df
    count = int(df.isna().any(axis=1).sum())
    if count == 0:
        print("没有包含缺失值的记录。")
        return
    if not ask_yes_no(f"确认删除 {count} 条含缺失值的记录？", default=False):
        print("已取消。")
        return
    new_df = dp.drop_missing_rows(df)
    session.set_df(new_df)
    session.history.record("缺失值删除", f"删除 {count} 条记录，剩余 {len(new_df)} 条")
    print(f"已删除 {count} 条记录，剩余 {len(new_df)} 条。")


def act_fill_missing(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择需要填充的数值型字段（单选）：", numeric_only=True, single=True)[0]
    method = _pick(FILL_OPTIONS, "请选择填充方式：", default="1")
    if method == "custom":
        value = ask_float("请输入自定义填充值")
        method = f"custom:{value}"
    before = int(session.df[column].isna().sum())
    new_df = dp.handle_missing_values_fill(session.df, column, method)
    session.set_df(new_df)
    session.history.record("缺失值填充", f"字段 {column}，方式 {method}，填充 {before} 个缺失值")
    print(f"字段 {column} 已填充 {before} 个缺失值。")


def act_iqr_outliers(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择数值型字段（单选）：", numeric_only=True, single=True)[0]
    lower, upper = an.iqr_bounds(session.df, column)
    print(f"IQR 判定边界：下界 {lower:.4f}，上界 {upper:.4f}")
    result = an.detect_outliers_iqr(session.df, column)
    print(f"检测到 {len(result)} 条异常记录。")
    _print_df(result)
    session.history.record("IQR异常值检测", f"字段 {column}，异常 {len(result)} 条", result)


def act_zscore(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择数值型字段（单选）：", numeric_only=True, single=True)[0]
    threshold = ask_float("请输入 Z-score 异常阈值（如 3）", default=3.0, min_value=0.0)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    mask = an.detect_outlier_mask(session.df, column, "zscore", threshold)
    result = an.zscore_normalize(session.df, column)
    print(f"Z-score 标准化完成，超过阈值 {threshold} 的异常值共 {int(mask.sum())} 个。")
    _print_df(result[[column, f"{column}_zscore"]], 20)
    session.history.record("Z-score标准化", f"字段 {column}，阈值 {threshold}，异常 {int(mask.sum())} 个", result)
    if ask_yes_no("是否将标准化结果保存为当前工作表的新列？", default=True):
        session.set_df(result)
        print("已保存。")


def act_handle_outliers(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择数值型字段（单选）：", numeric_only=True, single=True)[0]
    method = _pick(OUTLIER_METHOD_OPTIONS, "请选择异常值检测方法：", default="1")
    threshold = 3.0
    if method == "zscore":
        threshold = ask_float("请输入 Z-score 异常阈值（如 3）", default=3.0, min_value=0.0)
    action = _pick(OUTLIER_ACTION_OPTIONS, "请选择异常值处理方式：", default="1")
    new_df = an.handle_outliers(session.df, column, method, action, threshold)
    session.set_df(new_df)
    session.history.record("异常值处理", f"字段 {column}，方法 {method}，处理 {action}")
    print("异常值处理完成。")


# ============================================================ 统计分析

def act_descriptive(session):
    _need_data(session)
    df = session.df
    columns = ask_columns(df, "请选择需要统计的字段：", allow_all=True)
    for col in columns:
        stats = an.get_descriptive_stats(df, col)
        if "mean" in stats:
            print(f"\n【{col}】数值型")
            print(f"  均值: {stats['mean']:.4f}  中位数: {stats['median']:.4f}")
            print(f"  标准差: {stats['std']:.4f}  极差: {stats['range']:.4f}")
            print(f"  25%分位数: {stats['quartiles']['25%']:.4f}  75%分位数: {stats['quartiles']['75%']:.4f}")
        else:
            print(f"\n【{col}】分类型  唯一值数: {stats['unique_count']}  众数: {stats['mode']}")
            for value, count in stats["counts"].items():
                print(f"  {value}: 频数 {count}, 频率 {stats['frequencies'][value]:.2%}")
    session.history.record("描述性统计", f"字段 {', '.join(map(str, columns))}")


def act_frequency(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择数值型字段（单选）：", numeric_only=True, single=True)[0]
    bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=100)
    method = _pick(BIN_OPTIONS, "请选择分箱方式：", default="1")
    table = an.frequency_distribution(session.df, column, bins, method)
    _print_df(table)
    session.history.record("频数分布", f"字段 {column}，{method}，{bins} 组", table)


def act_correlation(session):
    _need_data(session)
    method = _pick(CORR_OPTIONS, "请选择相关系数方法：", default="1")
    corr = an.correlation_matrix(session.df, method)
    result = corr.round(4).reset_index()
    result = result.rename(columns={result.columns[0]: "字段"})
    _print_df(result, 200)
    session.history.record("相关系数", f"方法 {method}", result)


# ============================================================ 数据拆分与导出

def act_split_excel(session):
    _need_data(session)
    column = ask_columns(session.df, "请选择拆分字段（单选，取值将作为工作表名与文件名）：", single=True)[0]
    groups = ex.split_by_column(session.df, column)
    print(f"共拆分为 {len(groups)} 组。")
    out_dir = ask_text("请输入输出目录", default=os.path.join(OUTPUT_DIR, "split_excel"))
    paths = ex.export_split_excel(groups, out_dir, _export_formatter(session))
    for path in paths:
        print(f"已生成：{path}")
    session.history.record("拆分导出Excel", f"字段 {column}，{len(paths)} 个文件，目录 {out_dir}")


def act_batch_csv(session):
    scope = _pick(SCOPE_OPTIONS, "请选择导出范围：", default="1")
    if scope == "current":
        _need_data(session)
        frames = {session.active: session.df}
    elif scope == "all":
        if not session.sheets:
            raise ValueError("尚未导入数据，请先执行“数据导入”。")
        frames = dict(session.sheets)
    else:
        _need_data(session)
        column = ask_columns(session.df, "请选择拆分字段（单选）：", single=True)[0]
        frames = ex.split_by_column(session.df, column)
    delimiter = _pick(DELIMITER_OPTIONS, "请选择 CSV 分隔符：", default="1")
    encoding = ask_text("请输入文件编码", default="utf-8-sig")
    out_dir = ask_text("请输入输出目录", default=os.path.join(OUTPUT_DIR, "csv"))
    paths = ex.export_csv_batch(frames, out_dir, delimiter, encoding, _export_formatter(session))
    for path in paths:
        print(f"已生成：{path}")
    session.history.record("批量导出CSV", f"{len(paths)} 个文件，目录 {out_dir}")


def act_export_excel(session):
    _need_data(session)
    path = ask_text("请输入输出文件路径", default=os.path.join(OUTPUT_DIR, "export.xlsx"))
    ex.export_excel_workbook({session.active: session.df}, path, _export_formatter(session))
    print(f"已导出：{path}")
    session.history.record("导出Excel", f"工作表 {session.active}，文件 {path}")


# ============================================================ 历史记录

def act_view_history(session):
    session.history.show()


def act_view_history_result(session):
    if not session.history.entries:
        raise ValueError("暂无历史记录。")
    entry_id = ask_int("请输入历史记录编号")
    session.history.show_result(entry_id)


def act_save_history(session):
    path = ask_text("请输入保存路径", default=os.path.join(OUTPUT_DIR, "history.json"))
    session.history.save(path)
    print(f"历史记录已保存：{path}")


def act_load_history(session):
    path = ask_text("请输入历史记录文件路径", default=os.path.join(OUTPUT_DIR, "history.json"))
    count = session.history.load(path)
    print(f"已加载 {count} 条历史记录。")


# ============================================================ 菜单结构

IMPORT_ACTIONS = {
    "1": ("导入Excel文件（单表/批量）", act_import),
    "2": ("切换当前工作表", act_switch_sheet),
    "3": ("查看字段元数据与缺失比例", act_metadata),
    "4": ("数据预览", act_preview),
    "5": ("设置预览行数", act_set_preview_rows),
}
FORMAT_ACTIONS = {
    "1": ("行转列（聚合）", act_rows_to_columns),
    "2": ("列转行（逐行模式）", act_columns_to_rows),
    "3": ("枚举值替换", act_enum_replace),
    "4": ("数值格式化", act_number_format),
    "5": ("日期标准化（ISO 8601）", act_date_standardize),
    "6": ("字符串处理", act_string_process),
    "7": ("查看导出格式规则", act_show_rules),
    "8": ("清空导出格式规则", act_clear_rules),
}
CLEAN_ACTIONS = {
    "1": ("缺失值统计（按记录）", act_missing_stats),
    "2": ("缺失值删除", act_drop_missing),
    "3": ("缺失值填充（仅数值字段）", act_fill_missing),
    "4": ("异常值检测（IQR）", act_iqr_outliers),
    "5": ("Z-score 标准化与阈值判定", act_zscore),
    "6": ("异常值处理（标记/替换）", act_handle_outliers),
}
STATS_ACTIONS = {
    "1": ("描述性统计", act_descriptive),
    "2": ("数值字段频数分布", act_frequency),
    "3": ("相关系数矩阵", act_correlation),
}
EXPORT_ACTIONS = {
    "1": ("按分类字段拆分并导出为独立Excel文件", act_split_excel),
    "2": ("批量导出CSV", act_batch_csv),
    "3": ("导出当前数据为Excel", act_export_excel),
}
HISTORY_ACTIONS = {
    "1": ("查看操作历史", act_view_history),
    "2": ("查看某条历史结果", act_view_history_result),
    "3": ("保存历史记录", act_save_history),
    "4": ("加载历史记录", act_load_history),
}

MAIN_OPTIONS = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史记录",
    "0": "退出程序",
}


def submenu(title, options):
    """显示子菜单，返回 (类型, 值)：main 返回主菜单，jump 切换模块，option 为功能编号。"""
    print(f"\n===== {title} =====")
    for key, label in options.items():
        print(f"  {key}. {label}")
    print("  0. 返回主菜单")
    print("  提示：输入 g+模块编号（如 g4）可直接切换到其他功能模块。")
    while True:
        raw = ask("请选择操作: ").lower()
        if raw == "0":
            return "main", None
        if raw in options:
            return "option", raw
        if len(raw) == 2 and raw[0] == "g" and raw[1] in HANDLERS:
            return "jump", raw[1]
        print("输入无效：请输入菜单中的编号，或输入 0 返回主菜单。")


def run_module(session, title, actions):
    options = {key: label for key, (label, _) in actions.items()}
    while True:
        kind, choice = submenu(title, options)
        if kind == "main":
            return None
        if kind == "jump":
            return choice
        try:
            actions[choice][1](session)
        except Exception as exc:  # 所有业务错误统一以中文提示反馈，不中断程序
            print(f"操作失败：{exc}")


def menu_import(session):
    return run_module(session, "数据导入与元数据", IMPORT_ACTIONS)


def menu_format(session):
    return run_module(session, "数据格式操作", FORMAT_ACTIONS)


def menu_clean(session):
    return run_module(session, "数据内容清洗", CLEAN_ACTIONS)


def menu_stats(session):
    return run_module(session, "统计分析", STATS_ACTIONS)


def menu_export(session):
    return run_module(session, "数据拆分与导出", EXPORT_ACTIONS)


def menu_history(session):
    return run_module(session, "操作历史记录", HISTORY_ACTIONS)


HANDLERS = {
    "1": menu_import,
    "2": menu_format,
    "3": menu_clean,
    "4": menu_stats,
    "5": menu_export,
    "6": menu_history,
}


def main_menu():
    return ask_choice("\n===== 主菜单 =====", MAIN_OPTIONS)


def main():
    print("欢迎使用命令行数据预处理与分析工具。")
    session = Session()
    pending = None
    try:
        while True:
            key = pending if pending else main_menu()
            pending = None
            if key == "0":
                print("感谢使用，再见！")
                break
            pending = HANDLERS[key](session)
    except KeyboardInterrupt:
        print("\n程序已被用户中断。")
