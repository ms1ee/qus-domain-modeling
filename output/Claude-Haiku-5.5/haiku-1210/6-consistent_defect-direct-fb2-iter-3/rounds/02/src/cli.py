"""Interactive command-line interface."""
import pandas as pd

from src import analysis as an
from src import data_io
from src import data_processor as dp
from src import exporter
from src import state
from src.utils import (NAV_HELP, QuitProgram, ReturnToMain, SwitchFunction,
                       ask_choice, ask_column, ask_float, ask_int, ask_text,
                       ask_yes_no, parse_index_selection, read_input)

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
]
DELIMITERS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("竖线 |", "|"),
    ("换行符", "\n"),
    ("制表符", "\t"),
    ("自定义", None),
]
ENCODINGS = ["utf-8-sig", "utf-8", "gbk"]
MAX_PRINT_ROWS = 30


# ---------------------------------------------------------------- helpers

def _title(text):
    print(f"\n{'=' * 60}\n{text}\n{'=' * 60}")


def _menu(title, options):
    _title(title)
    for key, label in options:
        print(f"  {key}. {label}")
    print(f"  {NAV_HELP}")
    return read_input("请选择: ")


def _require_data(session):
    if session.df is None:
        raise RuntimeError("请先在“数据导入”中导入数据")


def _show_table(df, limit=MAX_PRINT_ROWS):
    if len(df) > limit:
        print(df.head(limit).to_string(index=False))
        print(f"（仅显示前 {limit} 行，共 {len(df)} 行）")
    else:
        print(df.to_string(index=False))


def _preview(df, n=10):
    print(f"当前工作数据：{len(df)} 行 × {len(df.columns)} 列，前 {min(n, len(df))} 行预览：")
    _show_table(data_io.preview_data(df, n), limit=n)


def _numeric_columns(df):
    return [c for c in df.columns if an.is_numeric_series(df[c])]


def _ask_delimiter():
    labels = [label for label, _ in DELIMITERS]
    idx = ask_choice("请选择分隔符", labels, default=1)
    value = DELIMITERS[idx][1]
    if value is None:
        value = ask_text("请输入自定义分隔符（支持 \\t、\\n 转义）")
        value = value.replace("\\n", "\n").replace("\\t", "\t")
    return value


def _ask_multi_columns(columns, prompt):
    columns = list(columns)
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    text = ask_text(prompt)
    return [columns[i] for i in parse_index_selection(text, len(columns))]


def _ask_column_or_all(columns):
    columns = list(columns)
    items = ["全部字段"] + [str(c) for c in columns]
    idx = ask_choice("请选择字段", items)
    return columns if idx == 0 else [columns[idx - 1]]


def _format_op(session, operation, params, rule, transform):
    """Apply a formatting operation immediately, or store it as an export rule."""
    idx = ask_choice("请选择处理方式", ["立即应用到当前工作数据",
                                       "仅保存为导出格式规则（导出时应用）"], default=1)
    if idx == 0:
        session.df = transform(session.df)
        print("已应用到当前工作数据。")
        _preview(session.df)
        session.record(operation, params, "已立即应用到工作数据")
    else:
        session.format_rules.append(rule)
        session.record(operation, params, "已保存为导出格式规则")
        print(f"已加入导出格式规则（当前共 {len(session.format_rules)} 条）。")


# ---------------------------------------------------------------- main loop

def _print_main_menu(session):
    _title("主菜单")
    if session.df is not None:
        print(f"当前工作表：{session.current_sheet}"
              f"（{len(session.df)} 行 × {len(session.df.columns)} 列）")
    else:
        print("当前未导入数据")
    for key, label in MAIN_MENU:
        print(f"  {key}. {label}")
    print("  h. 操作历史记录")
    print("  q. 退出程序")
    print(f"  {NAV_HELP}")


def _dispatch(session, choice):
    handlers = {
        "1": data_import_menu,
        "2": format_menu,
        "3": cleaning_menu,
        "4": analysis_menu,
        "5": export_menu,
        "h": history_menu,
    }
    handler = handlers.get(choice.strip().lower())
    if handler is None:
        print("输入无效：请输入菜单中的功能编号（1-5）、h 或 q。")
        return
    handler(session)


def run():
    session = state.Session()
    pending = None
    print("欢迎使用命令行数据预处理与分析工具")
    while True:
        try:
            if pending is not None:
                choice, pending = pending, None
            else:
                _print_main_menu(session)
                choice = read_input("请选择功能编号: ")
            _dispatch(session, choice)
        except ReturnToMain:
            pending = None
        except SwitchFunction as exc:
            pending = exc.target
        except QuitProgram:
            print("感谢使用，程序已退出。")
            return
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")
            return
        except Exception as exc:  # keep the program alive on operation errors
            print(f"操作失败：{exc}")


# ---------------------------------------------------------------- 1. import

def data_import_menu(session):
    options = [
        ("1", "导入Excel文件"),
        ("2", "查看数据元数据"),
        ("3", "数据预览"),
        ("4", "切换工作表"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = _menu("1. 数据导入", options)
        if choice == "1":
            _import_file(session)
        elif choice == "2":
            _require_data(session)
            _show_metadata(session.df)
        elif choice == "3":
            _require_data(session)
            n = ask_int("请输入预览行数", 1, 1000, default=10)
            _show_table(data_io.preview_data(session.df, n), limit=n)
        elif choice == "4":
            _switch_sheet(session)
        elif choice == "0":
            return
        else:
            print("输入无效：请输入菜单中的编号。")


def _import_file(session):
    path = ask_text("请输入Excel文件路径（.xlsx/.xls）").strip('"').strip("'")
    names = data_io.list_sheet_names(path)
    print(f"共识别到 {len(names)} 个工作表：")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    text = ask_text("请选择要导入的工作表编号（如 1 / 1,3 / 2-4；all 为全部）",
                    default="all")
    selected = [names[i] for i in parse_index_selection(text, len(names))]
    workbook = data_io.read_sheets(path, selected)
    session.load_workbook(path, workbook)
    print(f"已导入 {len(selected)} 个工作表，当前工作表：{session.current_sheet}")
    _show_metadata(session.df)
    session.record("数据导入", {"文件": path, "工作表": selected},
                   f"导入 {len(selected)} 个工作表")


def _show_metadata(df):
    meta = data_io.build_metadata(df)
    meta["缺失比例"] = meta["缺失比例"].map(lambda v: f"{v:.2%}")
    print(f"记录数：{len(df)}  字段数：{len(df.columns)}")
    print(meta.to_string(index=False))
    print("说明：文本型字段不作为分类字段处理；数值字段唯一值超过 10 个视为数值型，否则视为分类型。")


def _switch_sheet(session):
    _require_data(session)
    names = list(session.workbook.keys())
    if len(names) < 2:
        print("当前仅有一个工作表。")
        return
    idx = ask_choice("请选择工作表", names)
    session.switch_sheet(names[idx])
    print(f"已切换到工作表：{session.current_sheet}")


# ---------------------------------------------------------------- 2. format

def format_menu(session):
    options = [
        ("1", "行列转换"),
        ("2", "枚举值替换"),
        ("3", "数值格式化"),
        ("4", "日期标准化（ISO 8601）"),
        ("5", "字符串处理"),
        ("6", "查看/清空导出格式规则"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = _menu("2. 数据格式操作", options)
        if choice == "0":
            return
        if choice not in {"1", "2", "3", "4", "5", "6"}:
            print("输入无效：请输入菜单中的编号。")
            continue
        _require_data(session)
        if choice == "1":
            _reshape_menu(session)
        elif choice == "2":
            _mapping_op(session)
        elif choice == "3":
            _numeric_op(session)
        elif choice == "4":
            _date_op(session)
        elif choice == "5":
            _string_op(session)
        elif choice == "6":
            _rules_menu(session)


def _reshape_menu(session):
    options = [("1", "行转列（按关键字段聚合）"),
               ("2", "列转行（逐行模式 / 宽表转长表）"),
               ("0", "返回")]
    choice = _menu("2.1 行列转换", options)
    if choice == "1":
        _row_to_column(session)
    elif choice == "2":
        _column_to_row(session)


def _row_to_column(session):
    df = session.df
    cols = list(df.columns)
    key = ask_column(cols, "请选择聚合关键字段（分组依据）")
    value = ask_column([c for c in cols if c != key], "请选择需要合并的值字段")
    delimiter = _ask_delimiter()
    connector = ask_text("请输入中间连接符（无则直接回车）", default="")
    prefix = ask_text("请输入前缀文本（无则直接回车）", default="")
    suffix = ask_text("请输入后缀文本（无则直接回车）", default="")
    result = dp.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
    session.df = result
    print("行转列完成，已替换当前工作数据。")
    _preview(result)
    session.record("行转列", {"聚合字段": str(key), "值字段": str(value),
                              "分隔符": delimiter, "连接符": connector,
                              "前缀": prefix, "后缀": suffix},
                   f"生成 {len(result)} 行", result)


def _column_to_row(session):
    df = session.df
    cols = list(df.columns)
    selected = _ask_multi_columns(cols, "请输入要转换的字段编号（如 1,2,3 或 2-4）")
    mode_idx = ask_choice("请选择转换模式", [
        "逐行模式：每行所选字段合并为一个文本（逗号分隔）",
        "宽表转长表：所选字段转为行",
    ], default=1)
    mode = "row" if mode_idx == 0 else "melt"
    quote, prefix, suffix = "none", "", ""
    if mode == "row":
        quote_idx = ask_choice("请选择文本标记方式", ["单引号 '", "双引号 \"", "不加标记"],
                               default=3)
        quote = ["single", "double", "none"][quote_idx]
        prefix = ask_text("请输入前缀文本（无则直接回车）", default="")
        suffix = ask_text("请输入后缀文本（无则直接回车）", default="")
    result = dp.column_to_row(df, selected, mode, quote, prefix, suffix)
    session.df = result
    print("列转行完成，已替换当前工作数据。")
    _preview(result)
    session.record("列转行", {"字段": [str(c) for c in selected], "模式": mode,
                              "文本标记": quote, "前缀": prefix, "后缀": suffix},
                   f"生成 {len(result)} 行", result)


def _mapping_op(session):
    df = session.df
    col = ask_column(list(df.columns), "请选择需要替换的字段")
    text = ask_text("请输入映射关系（格式：原值=新值，多组用逗号分隔，如 1=男,2=女）")
    mapping = dp.parse_mapping_text(text)
    _format_op(session, "枚举值替换", {"字段": str(col), "映射": mapping},
               {"type": "mapping", "column": col, "params": {"mapping": mapping}},
               lambda d: dp.map_values(d, col, mapping))


def _numeric_op(session):
    df = session.df
    nums = _numeric_columns(df)
    if not nums:
        raise ValueError("当前数据没有数值型字段")
    col = ask_column(nums, "请选择数值字段")
    decimals = ask_int("请输入保留小数位数（0-15）", 0, 15, default=2)
    mode = dp.NUMERIC_MODES[ask_choice("请选择数值格式", [
        "小数（四舍五入）", "百分比", "科学计数法"], default=1)]
    _format_op(session, "数值格式化", {"字段": str(col), "小数位": decimals, "格式": mode},
               {"type": "numeric", "column": col,
                "params": {"decimals": decimals, "mode": mode}},
               lambda d: dp.format_numeric(d, col, decimals, mode))


def _date_op(session):
    df = session.df
    col = ask_column(list(df.columns), "请选择日期字段")
    fmt_idx = ask_choice("请选择原始日期格式", [
        "自动识别", "YYYY/MM/DD (%Y/%m/%d)", "DD/MM/YYYY (%d/%m/%Y)",
        "MM/DD/YYYY (%m/%d/%Y)", "YYYYMMDD (%Y%m%d)"], default=1)
    input_format = [None, "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%Y%m%d"][fmt_idx]
    print("输出统一为 ISO 8601 格式：YYYY-MM-DD")
    _format_op(session, "日期标准化", {"字段": str(col), "原始格式": input_format},
               {"type": "date", "column": col, "params": {"input_format": input_format}},
               lambda d: dp.standardize_dates(d, col, input_format))


def _string_op(session):
    df = session.df
    col = ask_column(list(df.columns), "请选择字符串字段")
    labels = ["转大写", "转小写", "首字母大写", "去除首尾空格",
              "去除所有空格", "过滤特殊字符（保留字母、数字、汉字、下划线、空格）"]
    mode = dp.STRING_MODES[ask_choice("请选择字符串处理方式", labels, default=1)]
    _format_op(session, "字符串处理", {"字段": str(col), "模式": mode},
               {"type": "string", "column": col, "params": {"mode": mode}},
               lambda d: dp.process_strings(d, col, mode))


def _rules_menu(session):
    while True:
        rules = session.format_rules
        _title("导出格式规则")
        if not rules:
            print("当前没有导出格式规则。")
        for i, rule in enumerate(rules, 1):
            print(f"  {i}. [{rule['type']}] 字段={rule['column']} 参数={rule.get('params')}")
        idx = ask_choice("请选择操作", ["清空所有规则", "返回"], default=2)
        if idx == 0:
            session.format_rules = []
            print("已清空导出格式规则。")
        else:
            return


# ---------------------------------------------------------------- 3. cleaning

def cleaning_menu(session):
    options = [
        ("1", "缺失值统计（按记录维度）"),
        ("2", "删除缺失记录"),
        ("3", "缺失值填充（仅数值字段）"),
        ("4", "IQR 异常值检测与处理"),
        ("5", "Z-score 标准化与异常标记"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = _menu("3. 数据内容清洗", options)
        if choice == "0":
            return
        if choice not in {"1", "2", "3", "4", "5"}:
            print("输入无效：请输入菜单中的编号。")
            continue
        _require_data(session)
        if choice == "1":
            _show_missing(session)
        elif choice == "2":
            _delete_missing(session)
        elif choice == "3":
            _fill_missing(session)
        elif choice == "4":
            _iqr_outliers(session)
        elif choice == "5":
            _zscore(session)


def _show_missing(session):
    summary = an.missing_summary(session.df)
    print(f"总记录数：{summary['total_records']}")
    print(f"含缺失值记录数：{summary['records_with_missing']}")
    print(f"完整记录数：{summary['complete_records']}")
    print(f"含缺失值记录占比：{summary['missing_record_ratio']:.2%}")
    print("每条记录的缺失字段数分布：")
    for count, records in summary["missing_count_distribution"].items():
        print(f"  缺失 {count} 个字段的记录：{records} 条")
    session.record("缺失值统计", {}, f"含缺失记录 {summary['records_with_missing']} 条",
                   summary)


def _delete_missing(session):
    df = session.df
    scope = ask_choice("请选择删除范围", ["任一字段缺失即删除整条记录",
                                         "仅考虑指定字段"], default=1)
    cols = None
    if scope == 1:
        cols = _ask_multi_columns(df.columns, "请选择参与判断的字段编号（如 1,3 或 all）")
    before = len(df)
    result = dp.delete_missing_records(df, cols)
    session.df = result
    print(f"已删除 {before - len(result)} 条含缺失值的记录，剩余 {len(result)} 条。")
    session.record("删除缺失记录", {"字段": [str(c) for c in cols] if cols else "全部"},
                   f"删除 {before - len(result)} 条")


def _fill_missing(session):
    df = session.df
    nums = _numeric_columns(df)
    if not nums:
        raise ValueError("没有可填充的数值型字段（缺失值填充仅适用于数值字段）")
    col = ask_column(nums, "请选择要填充的数值字段")
    idx = ask_choice("请选择填充方式", ["均值", "中位数", "众数", "自定义值"], default=1)
    if idx == 3:
        method = str(ask_float("请输入自定义填充值"))
    else:
        method = ["mean", "median", "mode"][idx]
    missing_before = int(df[col].isna().sum())
    result = dp.handle_missing_values_fill(df, col, method)
    session.df = result
    print(f"字段“{col}”已填充 {missing_before} 个缺失值。")
    session.record("缺失值填充", {"字段": str(col), "方式": method},
                   f"填充 {missing_before} 个缺失值")


def _iqr_outliers(session):
    df = session.df
    nums = _numeric_columns(df)
    if not nums:
        raise ValueError("没有可检测的数值型字段")
    col = ask_column(nums, "请选择要检测的数值字段")
    lower, upper, q1, q3, iqr = an.iqr_bounds(df[col])
    outliers = an.detect_outliers_iqr(df, col)
    print(f"Q1={q1:.4f}  Q3={q3:.4f}  IQR={iqr:.4f}")
    print(f"异常值边界：下界={lower:.4f}  上界={upper:.4f}")
    print(f"异常值数量：{len(outliers)}")
    if len(outliers):
        _show_table(outliers, 20)
    idx = ask_choice("请选择处理方式", [
        "仅查看结果（不修改数据）",
        "标记异常值（新增标记列）",
        "替换为边界值（截断）",
        "替换为中位数",
        "替换为缺失值",
    ], default=1)
    params = {"字段": str(col), "下界": lower, "上界": upper, "异常数": len(outliers)}
    if idx == 0:
        session.record("IQR异常检测", params, f"检测到 {len(outliers)} 个异常值", outliers)
        return
    if idx == 1:
        session.df = dp.mark_outliers_iqr(df, col)
        action = "已标记异常值"
    elif idx == 2:
        session.df = dp.replace_outliers_iqr(df, col, "clip")
        action = "已替换为边界值"
    elif idx == 3:
        session.df = dp.replace_outliers_iqr(df, col, "median")
        action = "已替换为中位数"
    else:
        session.df = dp.replace_outliers_iqr(df, col, "nan")
        action = "已替换为缺失值"
    print(action + "。")
    params["处理"] = action
    session.record("IQR异常检测", params, f"{action}（{len(outliers)} 个异常值）", outliers)


def _zscore(session):
    df = session.df
    nums = _numeric_columns(df)
    if not nums:
        raise ValueError("没有可处理的数值型字段")
    col = ask_column(nums, "请选择数值字段")
    threshold = ask_float("请输入 Z-score 阈值（大于 0，如 3）", min_value=0,
                          default=3, exclusive=True)
    result = dp.zscore_normalize(df, col, threshold)
    flag_col = f"{col}{dp.ZFLAG_SUFFIX}"
    flagged = int(result[flag_col].sum())
    session.df = result
    print(f"已生成 Z 分数列“{col}{dp.ZSCORE_SUFFIX}”，|Z| > {threshold} 的异常记录 {flagged} 条。")
    session.record("Z-score标准化", {"字段": str(col), "阈值": threshold},
                   f"异常记录 {flagged} 条")


# ---------------------------------------------------------------- 4. analysis

def analysis_menu(session):
    options = [
        ("1", "描述性统计"),
        ("2", "数值字段频数分布"),
        ("3", "相关系数分析"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = _menu("4. 统计分析", options)
        if choice == "0":
            return
        if choice not in {"1", "2", "3"}:
            print("输入无效：请输入菜单中的编号。")
            continue
        _require_data(session)
        if choice == "1":
            _descriptive(session)
        elif choice == "2":
            _frequency(session)
        elif choice == "3":
            _correlation(session)


def _print_stats(col, series, stats):
    kind = "数值型" if an.is_numerical_field(series) else "分类/文本型"
    print(f"\n--- 字段：{col}（{kind}）---")
    if "mean" in stats:
        print(f"均值：{stats['mean']:.4f}  中位数：{stats['median']:.4f}  "
              f"标准差：{stats['std']:.4f}  极差：{stats['range']:.4f}")
        print(f"25%分位数：{stats['quartiles']['25%']:.4f}  "
              f"75%分位数：{stats['quartiles']['75%']:.4f}")
    else:
        print(f"唯一值数量：{stats['unique_count']}  众数：{stats['mode']}")
        table = pd.DataFrame({
            "取值": list(stats["counts"].keys()),
            "频数": list(stats["counts"].values()),
            "频率": [stats["frequencies"][k] for k in stats["counts"]],
        })
        _show_table(table, 20)


def _descriptive(session):
    df = session.df
    targets = _ask_column_or_all(df.columns)
    results = {}
    for col in targets:
        try:
            stats = an.get_descriptive_stats(df, col)
        except (ValueError, KeyError) as exc:
            print(f"字段“{col}”统计失败：{exc}")
            continue
        results[str(col)] = stats
        _print_stats(col, df[col], stats)
    if results:
        session.record("描述性统计", {"字段": [str(c) for c in targets]},
                       f"统计 {len(results)} 个字段", results)


def _frequency(session):
    df = session.df
    nums = _numeric_columns(df)
    if not nums:
        raise ValueError("没有数值型字段可进行频数分布分析")
    col = ask_column(nums, "请选择数值字段")
    bins = ask_int("请输入分组数（2-100）", 2, 100, default=10)
    method = ["width", "frequency"][ask_choice("请选择分箱方式",
                                              ["等宽分箱", "等频分箱"], default=1)]
    table = an.frequency_distribution(df, col, bins, method)
    _show_table(table, 100)
    session.record("频数分布", {"字段": str(col), "分组数": bins, "方式": method},
                   f"{len(table)} 个区间", table)


def _correlation(session):
    df = session.df
    nums = _numeric_columns(df)
    if len(nums) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    method = ["pearson", "spearman"][ask_choice("请选择相关系数方法",
                                               ["Pearson（皮尔逊）",
                                                "Spearman（斯皮尔曼）"], default=1)]
    corr = an.correlation_matrix(df, method)
    print(corr.to_string())
    session.record("相关系数", {"方法": method}, f"{len(nums)} 个数值字段",
                   corr.reset_index())


# ---------------------------------------------------------------- 5. export

def export_menu(session):
    options = [
        ("1", "按字段拆分并导出为 Excel（多工作表）"),
        ("2", "按字段拆分并批量导出为 CSV"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = _menu("5. 数据拆分与导出", options)
        if choice == "0":
            return
        if choice not in {"1", "2"}:
            print("输入无效：请输入菜单中的编号。")
            continue
        _require_data(session)
        if choice == "1":
            _export_excel(session)
        else:
            _export_csv(session)


def _ask_split(session):
    col = ask_column(list(session.df.columns), "请选择拆分字段（分类取值）")
    groups = exporter.split_by_column(session.df, col)
    print(f"按字段“{col}”共拆分为 {len(groups)} 组：")
    for key, part in groups.items():
        print(f"  {key}: {len(part)} 行")
    return col, groups


def _ask_use_rules(session):
    if not session.format_rules:
        return None
    if ask_yes_no("是否应用已配置的格式规则？", default=True):
        return session.format_rules
    return None


def _export_excel(session):
    col, groups = _ask_split(session)
    path = ask_text("请输入输出 Excel 文件路径", default="拆分结果.xlsx")
    rules = _ask_use_rules(session)
    mapping = exporter.export_split_excel(groups, path, rules)
    print("导出完成，原值与工作表名对应关系：")
    for original, sheet in mapping:
        print(f"  {original} -> {sheet}")
    session.record("拆分导出Excel", {"字段": str(col), "文件": path,
                                    "应用格式规则": bool(rules)},
                   f"导出 {len(mapping)} 个工作表",
                   {"映射": [[str(a), str(b)] for a, b in mapping]})


def _export_csv(session):
    col, groups = _ask_split(session)
    delimiter = _ask_delimiter()
    enc_idx = ask_choice("请选择文件编码", ENCODINGS, default=1)
    encoding = ENCODINGS[enc_idx]
    out_dir = ask_text("请输入输出目录", default="csv_output")
    prefix = ask_text("请输入文件名前缀（无则直接回车）", default="")
    rules = _ask_use_rules(session)
    files = exporter.export_csv_batch(groups, out_dir, delimiter, encoding, rules, prefix)
    print("导出完成，生成文件：")
    for path in files:
        print(f"  {path}")
    session.record("拆分导出CSV", {"字段": str(col), "分隔符": delimiter,
                                  "编码": encoding, "目录": out_dir},
                   f"导出 {len(files)} 个文件", {"文件": files})


# ---------------------------------------------------------------- history

def history_menu(session):
    options = [
        ("1", "查看历史记录列表"),
        ("2", "查看某条记录详情（含结果）"),
        ("3", "保存历史记录到文件（JSON）"),
        ("4", "从文件加载历史记录"),
        ("0", "返回主菜单"),
    ]
    while True:
        choice = _menu("历史记录", options)
        if choice == "0":
            return
        if choice == "1":
            print(state.format_history(session.history))
        elif choice == "2":
            if not session.history:
                print("暂无操作历史记录。")
                continue
            idx = ask_int("请输入记录编号", 1, len(session.history))
            print(state.format_record_detail(session.history[idx - 1]))
        elif choice == "3":
            path = ask_text("请输入保存路径", default="history.json")
            state.save_history(session.history, path)
            print(f"已保存 {len(session.history)} 条记录到 {path}")
        elif choice == "4":
            path = ask_text("请输入历史记录文件路径")
            records = state.load_history(path)
            session.history.extend(records)
            print(f"已加载 {len(records)} 条历史记录。")
        else:
            print("输入无效：请输入菜单中的编号。")
