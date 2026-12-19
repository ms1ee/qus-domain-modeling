"""Interactive command-line interface with menus, input validation and state management."""
from __future__ import annotations

import os

import pandas as pd

from src import analysis, data_processor as dp, excel_io, splitter, transform as tf
from src.history import HistoryManager

OUTPUT_DIR = os.path.join(os.getcwd(), "output")

DATE_FORMATS = {
    "1": ("YYYY-MM-DD", "%Y-%m-%d"),
    "2": ("YYYY/MM/DD", "%Y/%m/%d"),
    "3": ("YYYY年MM月DD日", "%Y年%m月%d日"),
    "4": ("DD/MM/YYYY", "%d/%m/%Y"),
    "5": ("YYYYMMDD", "%Y%m%d"),
}

STRING_MODES = {
    "1": ("转大写", "upper"),
    "2": ("转小写", "lower"),
    "3": ("首字母大写", "title"),
    "4": ("去除首尾空格", "trim"),
    "5": ("去除所有空格", "remove_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}

FILL_METHODS = {
    "1": ("删除该字段缺失记录", "delete"),
    "2": ("均值填充", "mean"),
    "3": ("中位数填充", "median"),
    "4": ("众数填充", "mode"),
    "5": ("前向填充", "ffill"),
    "6": ("后向填充", "bfill"),
    "7": ("自定义常数填充", "constant"),
    "8": ("删除所有含缺失值的记录", "drop_all"),
}

OUTLIER_MODES = {
    "1": ("仅检测展示", "detect"),
    "2": ("标记异常值", "mark"),
    "3": ("截尾替换(限制在上下界内)", "clip"),
    "4": ("中位数替换", "median"),
}

MAIN_MENU = [
    ("数据导入与元数据解析", "import"),
    ("数据格式操作", "format"),
    ("数据内容清洗", "clean"),
    ("统计分析", "stats"),
    ("数据拆分与导出", "export"),
    ("历史记录管理", "history"),
]


# ---------------- Input helpers ----------------

def _numbered(pairs: list) -> dict:
    return {str(i): (label, value) for i, (label, value) in enumerate(pairs, 1)}


def _with_none(options: dict) -> dict:
    return {"0": ("不设置", None), **options}


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_choice(prompt: str, options: dict):
    """Show numbered options and return the value of the selected option."""
    for key, (label, _) in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(prompt)
        if raw in options:
            return options[raw][1]
        print("输入无效，请输入上面列表中的编号。")


def ask_int(prompt: str, min_value: int, max_value: int, default: int | None = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数。")
            continue
        if not min_value <= value <= max_value:
            print(f"请输入 {min_value} 到 {max_value} 之间的整数。")
            continue
        return value


def ask_optional_int(prompt: str, min_value: int, max_value: int) -> int | None:
    while True:
        raw = ask(prompt)
        if raw == "":
            return None
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数或直接回车。")
            continue
        if min_value <= value <= max_value:
            return value
        print(f"请输入 {min_value} 到 {max_value} 之间的整数。")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def _candidate_columns(df: pd.DataFrame, exclude=(), numeric_only: bool = False) -> list:
    return [c for c in df.columns
            if c not in exclude and (not numeric_only or analysis.is_numeric_column(df[c]))]


def _resolve_column(candidates: list, token: str):
    if token.isdigit() and 1 <= int(token) <= len(candidates):
        return candidates[int(token) - 1]
    for c in candidates:
        if str(c) == token:
            return c
    return None


def ask_column(df: pd.DataFrame, prompt: str, exclude=(), numeric_only: bool = False,
               optional: bool = False):
    """Select one column by number or name. Returns None if no candidates or optional and skipped."""
    candidates = _candidate_columns(df, exclude, numeric_only)
    if not candidates:
        print("没有可用的字段。")
        return None
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    while True:
        raw = ask(prompt)
        if optional and raw == "":
            return None
        col = _resolve_column(candidates, raw)
        if col is not None:
            return col
        print("字段选择无效，请输入列表中的编号或字段名。")


def ask_columns(df: pd.DataFrame, prompt: str, exclude=(), numeric_only: bool = False,
                min_count: int = 1) -> list:
    """Select multiple columns (comma separated numbers or names)."""
    candidates = _candidate_columns(df, exclude, numeric_only)
    if len(candidates) < min_count:
        print(f"可用字段不足，至少需要 {min_count} 个字段。")
        return []
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c}")
    while True:
        raw = ask(prompt).replace("，", ",")
        tokens = [t.strip() for t in raw.split(",") if t.strip()]
        selected = []
        valid = True
        for token in tokens:
            col = _resolve_column(candidates, token)
            if col is None:
                print(f"字段选择无效: {token}")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if not valid:
            continue
        if len(selected) < min_count:
            print(f"请至少选择 {min_count} 个字段。")
            continue
        return selected


def _print_obj(obj, indent: int = 0) -> None:
    pad = "  " * indent
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict):
                print(f"{pad}{k}:")
                _print_obj(v, indent + 1)
            else:
                print(f"{pad}{k}: {v}")
    else:
        print(f"{pad}{obj}")


# ---------------- Application ----------------

class DataToolCLI:
    """Command-line application controller holding the session state."""

    def __init__(self, output_dir: str = OUTPUT_DIR) -> None:
        self.workbook: excel_io.WorkbookInfo | None = None
        self.sheets: dict[str, pd.DataFrame] = {}
        self.active_sheet: str | None = None
        self.df: pd.DataFrame | None = None
        self.preview_rows = 5
        self.formatting_rule = dp.FormattingRule()
        self.history = HistoryManager(output_dir)
        self.handlers = {
            "import": self._menu_import,
            "format": self._menu_format,
            "clean": self._menu_clean,
            "stats": self._menu_stats,
            "export": self._menu_export,
            "history": self._menu_history,
        }

    # ----- navigation -----

    def run(self) -> None:
        print("=== 命令行数据预处理与分析工具 ===")
        try:
            next_key = None
            while True:
                key = next_key if next_key is not None else self._choose_main_menu()
                if key is None:
                    print("程序已退出，再见！")
                    break
                next_key = self.handlers[key]()
        except (EOFError, KeyboardInterrupt):
            print("\n程序已退出。")

    def _choose_main_menu(self) -> str | None:
        print("\n========== 主菜单 ==========")
        for i, (label, _) in enumerate(MAIN_MENU, 1):
            print(f"{i}. {label}")
        print("0. 退出程序")
        while True:
            choice = ask("请输入功能编号: ")
            if choice == "0":
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(MAIN_MENU):
                return MAIN_MENU[int(choice) - 1][1]
            print("输入无效，请输入主菜单中的编号。")

    def _submenu(self, title: str, actions: list) -> str | None:
        while True:
            print(f"\n----- {title} -----")
            for i, (label, _) in enumerate(actions, 1):
                print(f"{i}. {label}")
            print("0. 返回主菜单")
            print("9. 直接切换到其他功能")
            choice = ask("请输入功能编号: ")
            if choice == "0":
                return None
            if choice == "9":
                return self._choose_main_menu()
            if not choice.isdigit() or not 1 <= int(choice) <= len(actions):
                print("输入无效，请输入菜单中的编号。")
                continue
            try:
                actions[int(choice) - 1][1]()
            except Exception as exc:
                print(f"操作失败: {exc}")

    def _need_data(self) -> bool:
        if self.df is None:
            print("尚未导入数据，请先在【数据导入与元数据解析】中导入工作表。")
            return False
        return True

    def _source_name(self) -> str:
        return self.workbook.file_name if self.workbook else "未知"

    def _offer_save(self, operation: str, result) -> None:
        if ask_yes_no("是否将本次结果保存到历史记录?", default=True):
            entry = self.history.save_result(operation, result, self._source_name())
            print(f"已保存历史结果: {entry.result_file_path}")

    # ----- menus -----

    def _menu_import(self) -> str | None:
        return self._submenu("数据导入与元数据解析", [
            ("导入Excel文件(单个或批量工作表)", self._import_file),
            ("切换当前工作表", self._switch_sheet),
            ("查看数据元数据", self._show_metadata),
            ("数据预览", self._preview),
            ("设置预览行数", self._set_preview_rows),
        ])

    def _menu_format(self) -> str | None:
        return self._submenu("数据格式操作", [
            ("行列转换(行转列 / 列转行逐行模式)", self._action_row_column),
            ("枚举值映射替换", self._action_mapping),
            ("数值格式化(小数位/百分比/科学计数法)", self._action_number),
            ("日期标准化", self._action_date),
            ("字符串处理", self._action_string),
            ("设置导出格式规则", self._action_format_rule),
        ])

    def _menu_clean(self) -> str | None:
        return self._submenu("数据内容清洗", [
            ("缺失值统计", self._action_missing_stats),
            ("缺失值处理", self._action_missing_fill),
            ("IQR异常值检测与处理", self._action_outliers),
            ("Z-score标准化", self._action_zscore),
        ])

    def _menu_stats(self) -> str | None:
        return self._submenu("统计分析", [
            ("描述性统计", self._action_descriptive),
            ("数据分布分析(频数分布)", self._action_frequency),
            ("相关系数分析", self._action_correlation),
        ])

    def _menu_export(self) -> str | None:
        return self._submenu("数据拆分与导出", [
            ("按分类字段拆分并导出Excel", self._action_export),
        ])

    def _menu_history(self) -> str | None:
        return self._submenu("历史记录管理", [
            ("查看历史记录列表", self._history_list),
            ("查看历史结果", self._history_view),
            ("加载历史结果为当前数据", self._history_load),
            ("保存当前数据为历史结果", self._history_save_current),
        ])

    # ----- import -----

    def _import_file(self) -> None:
        raw = ask("请输入Excel文件路径(.xlsx/.xls): ")
        info = excel_io.open_workbook(raw)
        self.workbook = info
        print(f"文件名: {info.file_name}\n文件格式: {info.file_format}\n工作表数量: {info.sheet_count}")
        for i, name in enumerate(info.sheet_names, 1):
            print(f"  {i}. {name}")
        print("导入方式: 1. 选择单个工作表  2. 批量导入全部工作表  0. 取消")
        mode = ask("请选择导入方式(0/1/2): ")
        if mode == "0":
            print("已取消导入。")
            return
        if mode == "1":
            idx = ask_int(f"请输入工作表编号(1-{info.sheet_count}): ", 1, info.sheet_count)
            names = [info.sheet_names[idx - 1]]
        elif mode == "2":
            names = list(info.sheet_names)
        else:
            print("输入无效，已取消导入。")
            return
        self.sheets = excel_io.read_worksheets(info.file_path, names)
        if len(names) > 1:
            print("请选择当前活动工作表:")
            pos = ask_int(f"请输入工作表编号(1-{len(names)}，默认1): ", 1, len(names), default=1)
            self.active_sheet = names[pos - 1]
        else:
            self.active_sheet = names[0]
        self.df = self.sheets[self.active_sheet].copy()
        print(f"已导入 {len(self.sheets)} 个工作表，当前工作表: {self.active_sheet}")
        self._show_metadata()

    def _switch_sheet(self) -> None:
        if not self.sheets:
            print("尚未导入工作表。")
            return
        options = _numbered([(name, name) for name in self.sheets])
        self.active_sheet = ask_choice("请选择工作表编号: ", options)
        self.df = self.sheets[self.active_sheet].copy()
        print(f"当前工作表已切换为: {self.active_sheet}")

    def _show_metadata(self) -> None:
        if not self._need_data():
            return
        print(f"\n当前工作表: {self.active_sheet}  行数: {len(self.df)}  列数: {self.df.shape[1]}")
        print(f"{'字段名':<20}{'数据类型':<10}{'缺失率':>10}")
        for item in excel_io.get_field_metadata(self.df):
            print(f"{item['name']:<20}{item['data_type']:<10}{item['missing_rate']:>10.2%}")

    def _show_df(self, df: pd.DataFrame, n: int | None = None) -> None:
        print(df.head(n or self.preview_rows).to_string(index=False))

    def _preview(self) -> None:
        if not self._need_data():
            return
        print(f"前 {self.preview_rows} 行数据预览:")
        self._show_df(excel_io.preview_rows(self.df, self.preview_rows))

    def _set_preview_rows(self) -> None:
        self.preview_rows = ask_int("请输入预览行数(1-1000): ", 1, 1000, default=self.preview_rows)
        print(f"预览行数已设置为 {self.preview_rows}")

    # ----- format operations -----

    def _action_row_column(self) -> None:
        if not self._need_data():
            return
        mode = ask_choice("请选择转换模式: ", {
            "1": ("行转列(按关键字段聚合)", tf.MODE_ROW_TO_COLUMN),
            "2": ("列转行(逐行模式)", tf.MODE_COLUMN_TO_ROW),
        })
        key_field = None
        if mode == tf.MODE_ROW_TO_COLUMN:
            key_field = ask_column(self.df, "请选择聚合关键字段(编号或字段名): ")
            if key_field is None:
                return
            values = ask_columns(self.df, "请选择参与合并的字段(多个用逗号分隔): ", exclude=[key_field])
        else:
            values = ask_columns(self.df, "请选择需要逐行转换的字段(多个用逗号分隔): ")
            key_field = ask_column(self.df, "请选择保留的标识字段(直接回车跳过): ",
                                   exclude=values, optional=True)
        if not values:
            return
        delimiter = ask_choice("请选择分隔符: ", _numbered(tf.DELIMITER_OPTIONS))
        connector = ask("请输入连接符(可留空): ")
        prefix = ask("请输入前缀文本(可留空): ")
        suffix = ask("请输入后缀文本(可留空): ")
        text_mark = "none"
        if mode == tf.MODE_COLUMN_TO_ROW:
            text_mark = ask_choice("请选择文本标记方式: ", _numbered(tf.TEXT_MARK_OPTIONS))
        config = tf.RowColumnTransformation(
            mode=mode, key_field=key_field, value_fields=values, delimiter=delimiter,
            connector=connector, prefix=prefix, suffix=suffix, text_mark_mode=text_mark)
        result = tf.transform(self.df, config)
        print(f"转换完成，共 {len(result)} 行。预览:")
        self._show_df(result)
        if ask_yes_no("是否将转换结果设为当前工作数据?"):
            self.df = result
            print("当前工作数据已更新。")
        self._offer_save("行列转换", result)

    def _action_mapping(self) -> None:
        if not self._need_data():
            return
        path = ask("请输入映射表文件路径(.xlsx/.xls/.csv，第一列原值，第二列新值): ")
        mapping = dp.load_mapping_table(path)
        print(f"已加载映射 {len(mapping)} 条。")
        column = ask_column(self.df, "请选择需要替换的字段(编号或字段名): ")
        if column is None:
            return
        self.df = dp.replace_by_mapping(self.df, column, mapping)
        print("枚举值替换完成。")
        self._show_df(self.df)

    def _action_number(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择数值字段(编号或字段名): ", numeric_only=True)
        if column is None:
            return
        decimals = ask_int("请输入小数位数(0-10，默认2): ", 0, 10, default=2)
        number_format = ask_choice("请选择数值格式: ", {
            "1": ("小数", "decimal"),
            "2": ("百分比", "percent"),
            "3": ("科学计数法", "scientific"),
        })
        self.df = dp.format_numeric(self.df, column, decimals, number_format)
        self.formatting_rule.decimal_places = decimals
        self.formatting_rule.number_format = number_format
        print("数值格式化完成。")
        self._show_df(self.df)

    def _action_date(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择日期字段(编号或字段名): ")
        if column is None:
            return
        date_format = ask_choice("请选择目标日期格式: ", DATE_FORMATS)
        fmt_value = date_format
        self.df = dp.standardize_dates(self.df, column, fmt_value)
        self.formatting_rule.date_format = fmt_value
        print("日期标准化完成。")
        self._show_df(self.df)

    def _action_string(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择字符串字段(编号或字段名): ")
        if column is None:
            return
        mode = ask_choice("请选择字符串处理模式: ", STRING_MODES)
        self.df = dp.process_strings(self.df, column, mode)
        self.formatting_rule.string_processing_mode = mode
        print("字符串处理完成。")
        self._show_df(self.df)

    def _action_format_rule(self) -> None:
        print("设置导出时应用的格式规则(留空或选择0表示不设置):")
        decimals = ask_optional_int("统一小数位数(0-10): ", 0, 10)
        number_format = ask_choice("数值格式: ", _with_none({
            "1": ("小数", "decimal"),
            "2": ("百分比", "percent"),
            "3": ("科学计数法", "scientific"),
        }))
        date_format = ask_choice("日期格式: ", _with_none(
            {k: (label, fmt) for k, (label, fmt) in DATE_FORMATS.items()}))
        string_mode = ask_choice("字符串处理模式: ", _with_none(STRING_MODES))
        self.formatting_rule = dp.FormattingRule(
            decimal_places=decimals, number_format=number_format,
            date_format=date_format, string_processing_mode=string_mode)
        print("格式规则已更新。")

    # ----- cleaning -----

    def _action_missing_stats(self) -> None:
        if not self._need_data():
            return
        stats = dp.get_missing_statistics(self.df)
        print(f"缺失单元格总数: {stats['total_missing']}")
        print("按字段统计:")
        print(stats["by_field"].to_string(index=False))
        rate = stats["missing_record_rate"]
        print(f"含缺失值的记录数: {stats['missing_record_count']} (占比 {rate:.2%})")
        if not stats["by_record"].empty:
            print(f"含缺失值的记录(前 {self.preview_rows} 条):")
            self._show_df(stats["by_record"])

    def _action_missing_fill(self) -> None:
        if not self._need_data():
            return
        method = ask_choice("请选择缺失值处理方式: ", _numbered_fill())
        if method == "drop_all":
            before = len(self.df)
            self.df = dp.delete_rows_with_missing(self.df)
            print(f"已删除含缺失值的记录 {before - len(self.df)} 条，剩余 {len(self.df)} 行。")
            return
        column = ask_column(self.df, "请选择需要处理的字段(编号或字段名): ")
        if column is None:
            return
        if method == "constant":
            value = ask("请输入填充常数: ")
            if value == "":
                print("填充常数不能为空。")
                return
            method = f"{dp.CONSTANT_PREFIX}{value}"
        self.df = dp.handle_missing_values_fill(self.df, column, method)
        print("缺失值处理完成。")
        self._show_df(self.df)

    def _action_outliers(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择数值字段(编号或字段名): ", numeric_only=True)
        if column is None:
            return
        lower, upper = analysis.iqr_bounds(self.df, column)
        outliers = analysis.detect_outliers_iqr(self.df, column)
        print(f"IQR下界: {lower:.4f}  上界: {upper:.4f}  异常值数量: {len(outliers)}")
        if len(outliers):
            print(f"异常值明细(前 {self.preview_rows} 条):")
            self._show_df(outliers)
        mode = ask_choice("请选择异常值处理方式: ", OUTLIER_MODES)
        if mode == "detect":
            if len(outliers):
                self._offer_save("异常值检测", outliers)
            return
        self.df, info = dp.handle_outliers(self.df, column, mode)
        print(f"异常值处理完成(异常值数量 {info['outlier_count']})。")
        self._show_df(self.df)

    def _action_zscore(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择数值字段(编号或字段名): ", numeric_only=True)
        if column is None:
            return
        self.df, params = dp.zscore_normalize(self.df, column)
        print(f"均值: {params['mean']:.4f}  标准差: {params['standard_deviation']:.4f}")
        print(f"已新增字段: {column}_zscore")
        self._show_df(self.df)

    # ----- statistics -----

    def _action_descriptive(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择需要统计的字段(编号或字段名): ")
        if column is None:
            return
        stats = analysis.get_descriptive_stats(self.df, column)
        print(f"字段 {column} 的描述性统计:")
        _print_obj(stats, indent=1)
        self._offer_save("描述性统计", stats)

    def _action_frequency(self) -> None:
        if not self._need_data():
            return
        column = ask_column(self.df, "请选择数值字段(编号或字段名): ", numeric_only=True)
        if column is None:
            return
        method = ask_choice("请选择分箱方式: ", {
            "1": ("等宽分箱", "equal_width"),
            "2": ("等频分箱", "equal_frequency"),
        })
        bins = ask_int("请输入分箱数量(2-50，默认10): ", 2, 50, default=10)
        table = analysis.frequency_distribution(self.df, column, method, bins)
        print(table.to_string(index=False))
        self._offer_save("频数分布", table)

    def _action_correlation(self) -> None:
        if not self._need_data():
            return
        columns = ask_columns(self.df, "请选择至少两个数值字段(逗号分隔): ",
                              numeric_only=True, min_count=2)
        if not columns:
            return
        method = ask_choice("请选择相关系数方法: ", {
            "1": ("Pearson", "pearson"),
            "2": ("Spearman", "spearman"),
        })
        matrix = analysis.correlation_matrix(self.df, columns, method)
        print(matrix.round(4).to_string())
        table = matrix.round(6).reset_index().rename(columns={"index": "字段"})
        self._offer_save("相关系数分析", table)

    # ----- export -----

    def _action_export(self) -> None:
        if not self._need_data():
            return
        field_name = ask_column(self.df, "请选择拆分依据的分类字段(编号或字段名): ")
        if field_name is None:
            return
        unique_count = int(self.df[field_name].nunique(dropna=False))
        print(f"该字段共有 {unique_count} 个不同取值，将生成 {unique_count} 个Excel文件。")
        if unique_count > 100 and not ask_yes_no("取值数量较多，是否继续?"):
            return
        default_dir = os.path.join(OUTPUT_DIR, "split_results")
        raw = ask(f"请输入输出目录(直接回车使用 {default_dir}): ")
        output_dir = os.path.abspath(raw.strip('"')) if raw else default_dir
        apply_rule = ask_yes_no("导出时是否应用已配置的格式规则?", default=False)
        rule = self.formatting_rule if apply_rule else None
        exported = splitter.split_and_export(self.df, field_name, output_dir, rule)
        print(f"导出完成，共 {len(exported)} 个文件:")
        for item in exported:
            print(f"  工作表 {item['sheetName']} -> {item['filePath']} ({item['rowCount']} 行)")

    # ----- history -----

    def _pick_history(self, prompt: str) -> int | None:
        entries = self.history.entries
        if not entries:
            print("暂无历史记录。")
            return None
        return ask_int(prompt, 1, len(entries), default=None) - 1

    def _history_list(self) -> None:
        entries = self.history.entries
        if not entries:
            print("暂无历史记录。")
            return
        for i, entry in enumerate(entries, 1):
            print(f"{i}. [{entry.timestamp:%Y-%m-%d %H:%M:%S}] {entry.operation_type} "
                  f"来源: {entry.source_file} 文件: {entry.result_file_path}")

    def _history_view(self) -> None:
        index = self._pick_history("请输入要查看的历史记录编号: ")
        if index is None:
            return
        result = self.history.load_result(index)
        if isinstance(result, pd.DataFrame):
            print(f"共 {len(result)} 行，预览:")
            self._show_df(result)
        else:
            _print_obj(result, indent=1)

    def _history_load(self) -> None:
        index = self._pick_history("请输入要加载的历史记录编号: ")
        if index is None:
            return
        result = self.history.load_result(index)
        if not isinstance(result, pd.DataFrame):
            print("字典类型的历史结果不能作为数据集加载。")
            return
        self.df = result.copy()
        self.active_sheet = f"历史结果#{index + 1}"
        print(f"已加载历史结果为当前数据，共 {len(self.df)} 行。")
        self._show_df(self.df)

    def _history_save_current(self) -> None:
        if not self._need_data():
            return
        entry = self.history.save_result("当前数据快照", self.df, self._source_name())
        print(f"已保存历史结果: {entry.result_file_path}")


def _numbered_fill() -> dict:
    return {key: (label, value) for key, (label, value) in FILL_METHODS.items()}
