"""交互式命令行菜单与各功能流程控制模块。"""
import os

import pandas as pd

from src import analysis, data_loader, data_processor, exporter
from src.data_processor import FormattingRule, TransformationConfig
from src.history import OperationHistory
from src.io_utils import (
    NavigateMain,
    NavigateModule,
    ask,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
    print_columns,
    print_table,
    print_title,
)

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史记录"),
]

DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("|", "竖线 |"),
                     (" ", "空格"), ("\n", "换行")]
MARKING_OPTIONS = [("none", "不加引号"), ("single", "单引号 '"), ("double", "双引号 \"")]
NUMBER_OPTIONS = [("decimal", "普通小数"), ("percent", "百分比"), ("scientific", "科学计数法")]
DATE_OPTIONS = [("date", "ISO 8601 日期 YYYY-MM-DD"),
                ("datetime", "ISO 8601 日期时间 YYYY-MM-DDTHH:MM:SS")]
STRING_OPTIONS = [("upper", "转大写"), ("lower", "转小写"), ("title", "首字母大写"),
                  ("remove_spaces", "去除空格"), ("filter_special", "过滤特殊字符")]
IMPUTE_OPTIONS = [("mean", "均值"), ("median", "中位数"), ("mode", "众数"), ("custom", "自定义值")]
CSV_DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), ("\t", "制表符"), ("|", "竖线 |")]
ENCODING_OPTIONS = [("utf-8", "UTF-8"), ("utf-8-sig", "UTF-8（带BOM）"), ("gbk", "GBK")]
NUMBER_LABELS = dict(NUMBER_OPTIONS)
DATE_LABELS = dict(DATE_OPTIONS)
STRING_LABELS = dict(STRING_OPTIONS)


class AppState:
    def __init__(self):
        self.file_path: str | None = None
        self.sheet_names: list[str] = []
        self.sheets: dict[str, pd.DataFrame] = {}
        self.current_sheet: str | None = None
        self.df: pd.DataFrame | None = None
        self.preview_rows = 10
        self.formatting_rule = FormattingRule()
        self.history = OperationHistory()
        self.output_dir = "output"

    def set_current_sheet(self, name: str) -> None:
        self.current_sheet = name
        self.df = self.sheets[name].copy()

    def commit(self, df: pd.DataFrame, operation: str, summary: str) -> None:
        self.df = df
        self.history.record(operation, summary)
        print(f"操作完成：{summary}")
        print_table(df, self.preview_rows)


def require_data(state: AppState) -> bool:
    if state.df is None:
        print("请先在【数据导入】中导入数据。")
        return False
    return True


def _numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if data_loader.infer_data_type(df[c]) == data_loader.TYPE_NUMERIC]


def _columns_of_type(df: pd.DataFrame, data_type: str) -> list[str]:
    return [c for c in df.columns if data_loader.infer_data_type(df[c]) == data_type]


def _ask_positive_float(prompt: str) -> float:
    while True:
        value = ask_float(prompt)
        if value > 0:
            return value
        print("输入错误：阈值必须为正数。")


def _offer_save(state: AppState, df: pd.DataFrame, name: str) -> None:
    if ask_yes_no("是否将结果保存为 Excel 文件", default=False):
        path = state.history.save_result(df, state.output_dir, name)
        print(f"结果已保存至：{path}")


def _show_metadata(df: pd.DataFrame) -> None:
    rows = [
        {
            "字段名": meta.name,
            "数据类型": meta.data_type,
            "去重值数量": meta.distinct_count,
            "缺失比例": f"{meta.missing_ratio:.2%}",
            "是否分类字段": "是" if meta.is_categorical else "否",
        }
        for meta in data_loader.build_metadata(df)
    ]
    print(f"记录数：{len(df)}    字段数：{df.shape[1]}")
    print_table(pd.DataFrame(rows))


# ---------------------------------------------------------------------------
# 主菜单
# ---------------------------------------------------------------------------

def print_main_menu() -> None:
    print_title("主菜单")
    for key, label in MAIN_MENU:
        print(f"  {key}. {label}")
    print("  0. 退出程序")
    print("提示：输入 /m 返回主菜单，输入 /1 ~ /6 直接切换功能，输入 /q 退出程序。")


def run() -> None:
    state = AppState()
    dispatch = {
        "1": data_import_menu,
        "2": format_menu,
        "3": cleaning_menu,
        "4": analysis_menu,
        "5": export_menu,
        "6": history_menu,
    }
    pending = None
    while True:
        try:
            if pending is not None:
                choice, pending = pending, None
            else:
                print_main_menu()
                choice = ask("请输入功能编号: ")
            if choice == "0":
                print("感谢使用，再见！")
                return
            if choice not in dispatch:
                print("输入错误：请输入菜单中列出的编号。")
                continue
            dispatch[choice](state)
        except NavigateModule as nav:
            pending = nav.index
        except NavigateMain:
            pending = None


# ---------------------------------------------------------------------------
# 1. 数据导入
# ---------------------------------------------------------------------------

def _choose_sheets(names: list[str]) -> list[str]:
    print("工作表列表：")
    for index, name in enumerate(names, start=1):
        print(f"  {index}. {name}")
    while True:
        raw = ask("请输入工作表编号或名称（多个用逗号分隔，输入 all 批量导入全部）: ")
        if raw.lower() == "all":
            return list(names)
        tokens = [token.strip() for token in raw.split(",") if token.strip()]
        selected: list[str] = []
        error = None
        for token in tokens:
            if token in names:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            else:
                error = f"工作表 '{token}' 不存在。"
                break
            if name not in selected:
                selected.append(name)
        if error:
            print(f"输入错误：{error}")
            continue
        if not selected:
            print("输入错误：请至少选择一个工作表。")
            continue
        return selected


def data_import_menu(state: AppState) -> None:
    print_title("数据导入")
    while True:
        path = ask_text("请输入 Excel 文件路径(.xlsx/.xls): ").strip('"').strip("'")
        error = data_loader.validate_file_path(path)
        if error is None:
            break
        print(f"输入错误：{error}")

    try:
        sheet_names = data_loader.list_sheets(path)
    except Exception as exc:  # noqa: BLE001
        print(f"读取文件失败：{exc}")
        return
    if not sheet_names:
        print("该工作簿中没有任何工作表。")
        return
    print(f"工作簿格式：{os.path.splitext(path)[1].lower()}，共包含 {len(sheet_names)} 个工作表。")
    selected = _choose_sheets(sheet_names)
    try:
        sheets = data_loader.read_sheets(path, selected)
    except Exception as exc:  # noqa: BLE001
        print(f"读取工作表失败：{exc}")
        return

    state.file_path = path
    state.sheet_names = list(sheet_names)
    state.sheets = sheets
    state.set_current_sheet(selected[0])
    state.history.record("数据导入", f"导入 {os.path.basename(path)}，工作表：{', '.join(selected)}")
    print(f"成功导入 {len(selected)} 个工作表，当前工作表：{selected[0]}")
    _import_submenu(state)


def _import_submenu(state: AppState) -> None:
    while True:
        print_title(f"数据导入 - 当前工作表：{state.current_sheet}")
        print("  1. 查看元数据")
        print("  2. 数据预览")
        print("  3. 切换当前工作表")
        print("  0. 返回主菜单")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice == "1":
            _show_metadata(state.df)
        elif choice == "2":
            rows = ask_int("请输入预览行数（默认 10）: ", minimum=1, default=state.preview_rows)
            state.preview_rows = rows
            print_table(state.df, rows)
        elif choice == "3":
            names = list(state.sheets.keys())
            if len(names) < 2:
                print("当前仅导入了一个工作表。")
                continue
            for index, name in enumerate(names, start=1):
                print(f"  {index}. {name}")
            index = ask_int("请输入工作表编号: ", minimum=1, maximum=len(names))
            state.set_current_sheet(names[index - 1])
            print(f"已切换到工作表：{state.current_sheet}")
        else:
            print("输入错误：请输入菜单中列出的编号。")


# ---------------------------------------------------------------------------
# 2. 数据格式操作
# ---------------------------------------------------------------------------

def format_menu(state: AppState) -> None:
    handlers = {
        "1": _row_to_column,
        "2": _column_to_row,
        "3": _enum_replace,
        "4": _numeric_format,
        "5": _date_standardize,
        "6": _string_process,
        "7": _configure_formatting_rule,
    }
    while True:
        print_title("数据格式操作")
        print("  1. 行转列")
        print("  2. 列转行（逐行模式）")
        print("  3. 枚举值替换")
        print("  4. 数值格式化")
        print("  5. 日期标准化")
        print("  6. 字符串处理")
        print("  7. 配置格式规则")
        print("  0. 返回主菜单")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice not in handlers:
            print("输入错误：请输入菜单中列出的编号。")
            continue
        if choice != "7" and not require_data(state):
            return
        handlers[choice](state)


def _row_to_column(state: AppState) -> None:
    df = state.df
    print_columns(df.columns)
    key = ask_column("请选择聚合关键字字段: ", df.columns)
    while True:
        value = ask_column("请选择需要合并的取值字段: ", df.columns)
        if value != key:
            break
        print("输入错误：合并字段不能与聚合关键字相同。")
    print("请选择分隔符:")
    delimiter = ask_choice("请输入编号: ", DELIMITER_OPTIONS)
    connector = ask_text("请输入中间连接符（可直接回车留空）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
    config = TransformationConfig(delimiter=delimiter, connector=connector,
                                  prefix_text=prefix, suffix_text=suffix,
                                  aggregation_key=key)
    try:
        result = data_processor.row_to_column(df, value, config)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "行转列", f"按 {key} 聚合 {value}，共 {len(result)} 组")


def _column_to_row(state: AppState) -> None:
    df = state.df
    print_columns(df.columns)
    columns = ask_columns("请选择需要按行合并的字段（多个用逗号分隔）: ", df.columns)
    connector = ask_text("请输入中间连接符（可直接回车留空）: ", allow_empty=True)
    prefix = ask_text("请输入前缀文本（可留空）: ", allow_empty=True)
    suffix = ask_text("请输入后缀文本（可留空）: ", allow_empty=True)
    print("请选择文本标记方式:")
    marking = ask_choice("请输入编号: ", MARKING_OPTIONS)
    config = TransformationConfig(connector=connector, prefix_text=prefix,
                                  suffix_text=suffix, text_marking_mode=marking)
    try:
        result = data_processor.column_to_row(df, columns, config)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "列转行", f"合并字段 {', '.join(columns)}，共 {len(result)} 行（分隔符：逗号）")


def _enum_replace(state: AppState) -> None:
    df = state.df
    print_columns(df.columns)
    column = ask_column("请选择需要替换的字段: ", df.columns)
    print("请输入映射关系，格式：原值=新值，多组之间用分号或逗号分隔，例如：男=M;女=F")
    while True:
        text = ask_text("映射规则: ")
        try:
            mapping = data_processor.parse_mapping_text(text)
            break
        except ValueError as exc:
            print(f"输入错误：{exc}")
    try:
        result = data_processor.apply_mapping(df, column, mapping)
    except KeyError as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "枚举值替换", f"字段 {column} 应用 {len(mapping)} 组映射")


def _numeric_format(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if not numeric:
        print("当前数据中没有数值字段。")
        return
    rule = state.formatting_rule
    print(f"当前格式规则：小数位 {rule.decimal_places}，数值格式 {NUMBER_LABELS[rule.number_format]}"
          "（可通过【配置格式规则】修改）")
    print_columns(numeric)
    columns = ask_columns("请选择需要格式化的数值字段（多个用逗号分隔）: ", numeric)
    try:
        result = data_processor.format_numeric(df, columns, rule.decimal_places, rule.number_format)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "数值格式化", f"字段 {', '.join(columns)}，{NUMBER_LABELS[rule.number_format]}，"
                 f"{rule.decimal_places} 位小数")


def _date_standardize(state: AppState) -> None:
    df = state.df
    rule = state.formatting_rule
    print(f"当前日期格式：{DATE_LABELS[rule.date_format]}（可通过【配置格式规则】修改）")
    print_columns(df.columns)
    columns = ask_columns("请选择需要标准化的日期字段（多个用逗号分隔）: ", df.columns)
    try:
        result = data_processor.standardize_dates(df, columns, rule.date_format)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "日期标准化", f"字段 {', '.join(columns)}，格式 {DATE_LABELS[rule.date_format]}")


def _string_process(state: AppState) -> None:
    df = state.df
    text_columns = _columns_of_type(df, data_loader.TYPE_TEXT)
    if not text_columns:
        print("当前数据中没有文本字段。")
        return
    print_columns(text_columns)
    columns = ask_columns("请选择需要处理的文本字段（多个用逗号分隔）: ", text_columns)
    print("请选择字符串处理方式:")
    mode = ask_choice("请输入编号: ", STRING_OPTIONS)
    try:
        result = data_processor.process_strings(df, columns, mode)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "字符串处理", f"字段 {', '.join(columns)}，方式 {STRING_LABELS[mode]}")


def _configure_formatting_rule(state: AppState) -> None:
    rule = state.formatting_rule
    print_title("配置格式规则")
    decimals = ask_int("请输入小数位数（0-10）: ", minimum=0, maximum=10, default=rule.decimal_places)
    print("请选择数值格式:")
    number_format = ask_choice("请输入编号: ", NUMBER_OPTIONS)
    print("请选择日期格式:")
    date_format = ask_choice("请输入编号: ", DATE_OPTIONS)
    print("请选择字符串处理方式（可选择不处理）:")
    string_mode = ask_choice("请输入编号: ", STRING_OPTIONS + [("none", "不处理")])
    state.formatting_rule = FormattingRule(
        decimal_places=decimals,
        number_format=number_format,
        date_format=date_format,
        string_processing_mode=None if string_mode == "none" else string_mode,
    )
    print("格式规则已更新。")


# ---------------------------------------------------------------------------
# 3. 数据内容清洗
# ---------------------------------------------------------------------------

def cleaning_menu(state: AppState) -> None:
    handlers = {
        "1": _missing_stats,
        "2": _delete_missing,
        "3": _fill_missing,
        "4": _iqr_detect,
        "5": _zscore_normalize,
        "6": _outlier_handling,
    }
    while True:
        print_title("数据内容清洗")
        print("  1. 缺失值统计（按记录）")
        print("  2. 删除含缺失值的记录")
        print("  3. 缺失值填充（数值字段）")
        print("  4. IQR 异常值检测")
        print("  5. Z-score 标准化")
        print("  6. 异常值标记 / 替换")
        print("  0. 返回主菜单")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice not in handlers:
            print("输入错误：请输入菜单中列出的编号。")
            continue
        if not require_data(state):
            return
        handlers[choice](state)


def _missing_stats(state: AppState) -> None:
    stats = data_processor.missing_value_statistics(state.df)
    print(f"总记录数：{stats['total']}")
    print(f"含缺失值的记录数：{stats['with_missing']}")
    print(f"含缺失值的记录比例：{stats['ratio']:.2%}")


def _delete_missing(state: AppState) -> None:
    stats = data_processor.missing_value_statistics(state.df)
    if stats["with_missing"] == 0:
        print("当前数据不存在缺失值记录，无需删除。")
        return
    if not ask_yes_no(f"确认删除 {stats['with_missing']} 条含缺失值的记录吗", default=False):
        print("已取消删除。")
        return
    result = data_processor.delete_missing_records(state.df)
    state.commit(result, "删除缺失值", f"删除 {stats['with_missing']} 条含缺失值记录")


def _fill_missing(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if not numeric:
        print("当前数据中没有数值字段，无法进行缺失值填充。")
        return
    print_columns(numeric)
    column = ask_column("请选择需要填充的数值字段: ", numeric)
    print("请选择填充方式:")
    method = ask_choice("请输入编号: ", IMPUTE_OPTIONS)
    if method == "custom":
        while True:
            raw = ask_text("请输入自定义填充数值: ")
            try:
                float(raw)
                break
            except ValueError:
                print("输入错误：请输入有效的数值。")
        method_arg = f"custom:{raw}"
    else:
        method_arg = method
    try:
        result = data_processor.handle_missing_values_fill(df, column, method_arg)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    label = dict(IMPUTE_OPTIONS)[method]
    state.commit(result, "缺失值填充", f"字段 {column} 使用 {label} 填充")


def _iqr_detect(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if not numeric:
        print("当前数据中没有数值字段。")
        return
    print_columns(numeric)
    column = ask_column("请选择需要检测的数值字段: ", numeric)
    try:
        bounds = analysis.compute_iqr_bounds(df, column)
        outliers = analysis.detect_outliers_iqr(df, column)
    except (KeyError, ValueError) as exc:
        print(f"检测失败：{exc}")
        return
    print(f"Q1={bounds['q1']:.4f}  Q3={bounds['q3']:.4f}  IQR={bounds['iqr']:.4f}")
    print(f"异常值边界：[{bounds['lower']:.4f}, {bounds['upper']:.4f}]")
    print(f"检测到 {len(outliers)} 条异常记录")
    if not outliers.empty:
        print_table(outliers, state.preview_rows)


def _zscore_normalize(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if not numeric:
        print("当前数据中没有数值字段。")
        return
    print_columns(numeric)
    column = ask_column("请选择需要标准化的数值字段: ", numeric)
    threshold = _ask_positive_float("请输入 Z-score 异常阈值（如 3.0）: ")
    try:
        result = data_processor.zscore_normalize(df, column, threshold)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    outlier_count = int(result[f"{column}_Z异常"].sum())
    state.commit(result, "Z-score标准化",
                 f"字段 {column}，阈值 {threshold}，异常记录 {outlier_count} 条")


def _outlier_handling(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if not numeric:
        print("当前数据中没有数值字段。")
        return
    print_columns(numeric)
    column = ask_column("请选择需要处理的数值字段: ", numeric)
    print("请选择检测方法:")
    method = ask_choice("请输入编号: ", [("iqr", "IQR 四分位距法"), ("zscore", "Z-score 法")])
    threshold = 3.0
    if method == "zscore":
        threshold = _ask_positive_float("请输入 Z-score 阈值（如 3.0）: ")
    print("请选择处理方式:")
    mode = ask_choice("请输入编号: ", [("mark", "标记异常值（新增标记列）"),
                                       ("replace", "替换为边界值")])
    try:
        result = data_processor.handle_outliers(df, column, method, mode, threshold)
    except (KeyError, ValueError) as exc:
        print(f"操作失败：{exc}")
        return
    state.commit(result, "异常值处理", f"字段 {column}，检测 {method}，处理 {mode}")


# ---------------------------------------------------------------------------
# 4. 统计分析
# ---------------------------------------------------------------------------

def analysis_menu(state: AppState) -> None:
    handlers = {
        "1": _descriptive_stats,
        "2": _distribution,
        "3": _correlation,
    }
    while True:
        print_title("统计分析")
        print("  1. 描述性统计")
        print("  2. 数值字段频数分布")
        print("  3. 字段间相关系数")
        print("  0. 返回主菜单")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice not in handlers:
            print("输入错误：请输入菜单中列出的编号。")
            continue
        if not require_data(state):
            return
        handlers[choice](state)


def _descriptive_stats(state: AppState) -> None:
    df = state.df
    print_columns(df.columns)
    columns = ask_columns("请选择字段（多个用逗号分隔，输入 all 选择全部）: ", df.columns, allow_all=True)
    for column in columns:
        print_title(f"描述性统计 - {column}")
        try:
            stats = analysis.get_descriptive_stats(df, column)
        except (KeyError, ValueError) as exc:
            print(f"无法统计：{exc}")
            continue
        if analysis.is_numerical_column(df, column):
            print(f"均值：{stats['mean']:.4f}")
            print(f"中位数：{stats['median']:.4f}")
            print(f"标准差：{stats['std']:.4f}")
            print(f"极差：{stats['range']:.4f}")
            print(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
            print(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
        else:
            rows = [
                {"取值": key, "频数": count, "频率": f"{stats['frequencies'][key]:.2%}"}
                for key, count in stats["counts"].items()
            ]
            print_table(pd.DataFrame(rows), 50)
            print(f"众数：{stats['mode']}")
            print(f"唯一值数量：{stats['unique_count']}")


def _distribution(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if not numeric:
        print("当前数据中没有数值字段。")
        return
    print_columns(numeric)
    column = ask_column("请选择数值字段: ", numeric)
    print("请选择分箱方式:")
    method = ask_choice("请输入编号: ", [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")])
    bins = ask_int("请输入分箱数量（默认 10）: ", minimum=1, maximum=1000, default=10)
    try:
        table = analysis.frequency_distribution(df, column, method, bins)
    except (KeyError, ValueError) as exc:
        print(f"分析失败：{exc}")
        return
    print_table(table.assign(**{"频率": table["频率"].map(lambda v: f"{v:.2%}")}))
    _offer_save(state, table, f"频数分布_{column}")


def _correlation(state: AppState) -> None:
    df = state.df
    numeric = _numeric_columns(df)
    if len(numeric) < 2:
        print("数值字段不足两个，无法计算相关系数。")
        return
    print_columns(numeric)
    while True:
        columns = ask_columns("请选择两个及以上数值字段（多个用逗号分隔）: ", numeric)
        if len(columns) >= 2:
            break
        print("输入错误：请至少选择两个字段。")
    print("请选择相关系数方法:")
    method = ask_choice("请输入编号: ", [("pearson", "Pearson"), ("spearman", "Spearman")])
    try:
        matrix = analysis.correlation_analysis(df, columns, method)
    except (KeyError, ValueError) as exc:
        print(f"分析失败：{exc}")
        return
    rounded = matrix.round(4)
    print_table(rounded.reset_index().rename(columns={"index": "字段"}))
    state.history.record("相关系数分析", f"{method}，字段：{', '.join(columns)}")
    _offer_save(state, rounded.reset_index().rename(columns={"index": "字段"}),
                f"相关系数_{method}")


# ---------------------------------------------------------------------------
# 5. 数据拆分与导出
# ---------------------------------------------------------------------------

def export_menu(state: AppState) -> None:
    handlers = {"1": _split_export_excel, "2": _export_csv}
    while True:
        print_title("数据拆分与导出")
        print("  1. 按分类字段拆分并导出为 Excel 文件（每个取值一个文件）")
        print("  2. 批量导出为 CSV 文件")
        print("  0. 返回主菜单")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice not in handlers:
            print("输入错误：请输入菜单中列出的编号。")
            continue
        if not require_data(state):
            return
        handlers[choice](state)


def _make_formatter(state: AppState):
    """根据当前数据的字段类型构造格式规则应用函数。"""
    df = state.df
    numeric = _numeric_columns(df)
    dates = _columns_of_type(df, data_loader.TYPE_DATE)
    texts = _columns_of_type(df, data_loader.TYPE_TEXT)
    rule = state.formatting_rule
    text_columns = texts if rule.string_processing_mode else []

    def formatter(subset: pd.DataFrame) -> pd.DataFrame:
        return data_processor.apply_formatting_rule(subset, rule, numeric, dates, text_columns)

    return formatter


def _output_directory(state: AppState) -> str:
    raw = ask_text(f"请输入导出目录（默认 {state.output_dir}，直接回车使用默认值）: ", allow_empty=True)
    return raw or state.output_dir


def _base_name(state: AppState) -> str:
    default = os.path.splitext(os.path.basename(state.file_path or "data"))[0] or "data"
    raw = ask_text(f"请输入输出文件名前缀（默认 {default}）: ", allow_empty=True)
    return raw or default


def _split_export_excel(state: AppState) -> None:
    df = state.df
    print_columns(df.columns)
    field = ask_column("请选择拆分字段: ", df.columns)
    groups = exporter.split_by_field(df, field)
    print(f"将按 '{field}' 拆分为 {len(groups)} 个取值，并生成对应的 Excel 文件。")
    if not ask_yes_no("是否继续", default=True):
        print("已取消导出。")
        return
    apply_rule = ask_yes_no("导出时是否应用已配置的格式规则", default=False)
    formatter = _make_formatter(state) if apply_rule else None
    out_dir = _output_directory(state)
    base = _base_name(state)
    try:
        paths, notes = exporter.export_split_excel(groups, out_dir, base, formatter)
    except (OSError, ValueError) as exc:
        print(f"导出失败：{exc}")
        return
    for note in notes:
        print(f"提示：{note}")
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record("拆分导出Excel", f"按 {field} 拆分为 {len(paths)} 个Excel文件")


def _export_csv(state: AppState) -> None:
    df = state.df
    print("请选择分隔符:")
    delimiter = ask_choice("请输入编号: ", CSV_DELIMITER_OPTIONS)
    print("请选择编码:")
    encoding = ask_choice("请输入编号: ", ENCODING_OPTIONS)
    apply_rule = ask_yes_no("导出时是否应用已配置的格式规则", default=False)
    formatter = _make_formatter(state) if apply_rule else None
    out_dir = _output_directory(state)
    base = _base_name(state)
    split = ask_yes_no("是否按字段拆分后分别导出为多个 CSV 文件", default=False)
    try:
        if split:
            print_columns(df.columns)
            field = ask_column("请选择拆分字段: ", df.columns)
            groups = exporter.split_by_field(df, field)
            paths = exporter.export_split_csv(groups, out_dir, base, delimiter, encoding, formatter)
            summary = f"按 {field} 拆分导出 {len(paths)} 个CSV文件"
        else:
            data = formatter(df) if formatter else df
            path = os.path.join(out_dir, f"{base}.csv")
            exporter.export_dataframe_csv(data, path, delimiter, encoding)
            paths = [path]
            summary = f"导出 {len(data)} 行数据为 CSV"
    except (KeyError, OSError, ValueError) as exc:
        print(f"导出失败：{exc}")
        return
    print("导出完成，生成文件：")
    for path in paths:
        print(f"  {path}")
    state.history.record("导出CSV", summary)


# ---------------------------------------------------------------------------
# 6. 操作历史记录
# ---------------------------------------------------------------------------

def history_menu(state: AppState) -> None:
    while True:
        print_title("操作历史记录")
        print("  1. 查看历史记录")
        print("  2. 保存历史记录（JSON）")
        print("  3. 加载历史记录（JSON）")
        print("  4. 保存当前数据为 Excel 结果文件")
        print("  0. 返回主菜单")
        choice = ask("请选择: ")
        if choice == "0":
            return
        if choice == "1":
            state.history.display()
        elif choice == "2":
            default_path = os.path.join(state.output_dir, "history.json")
            raw = ask_text(f"请输入保存路径（默认 {default_path}）: ", allow_empty=True)
            path = state.history.save(raw or default_path)
            print(f"历史记录已保存至：{path}")
        elif choice == "3":
            raw = ask_text("请输入历史记录 JSON 文件路径: ")
            try:
                count = state.history.load(raw.strip('"').strip("'"))
                print(f"已加载 {count} 条历史记录。")
            except (FileNotFoundError, ValueError, OSError) as exc:
                print(f"加载失败：{exc}")
        elif choice == "4":
            if not require_data(state):
                continue
            name = ask_text("请输入结果文件名（不含扩展名）: ")
            try:
                path = state.history.save_result(state.df, state.output_dir, name)
                print(f"结果已保存至：{path}")
            except (OSError, ValueError) as exc:
                print(f"保存失败：{exc}")
        else:
            print("输入错误：请输入菜单中列出的编号。")
