"""Interactive command-line interface."""
import math

import pandas as pd

import analysis
import data_processor as dp
import io_utils
import splitter
from history import HistoryManager

DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("空格", " "), ("竖线 |", "|"), ("换行符", "\n")]
MARK_OPTIONS = [("不加标记", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
FILL_OPTIONS = [("均值", "mean"), ("中位数", "median"), ("众数", "mode"), ("自定义值", None)]
OUTLIER_OPTIONS = [
    ("标记（新增异常标记列）", "mark"),
    ("截尾（替换为 IQR 边界值）", "clip"),
    ("置空（替换为缺失值）", "nan"),
    ("删除异常记录", "remove"),
]
STRING_OPTIONS = [
    ("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
    ("去除首尾空格", "trim"), ("去除所有空格", "remove_spaces"), ("过滤特殊字符", "filter_special"),
]
NUM_FORMAT_OPTIONS = [("固定小数位", "fixed"), ("百分比", "percent"), ("科学计数法", "scientific")]
CORR_OPTIONS = [("Pearson", "pearson"), ("Spearman", "spearman")]
BIN_OPTIONS = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CSV_DELIMITERS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符 \\t", "\t")]
DEFAULT_OUTPUT_DIR = "output"


class BackToMain(Exception):
    """Raised when the user types 'm' to return to the main menu."""


class App:
    def __init__(self):
        self.workbooks = {}
        self.current = None
        self.format_rules = []
        self.history = HistoryManager()
        self.main_items = [
            ("数据导入", self.menu_import),
            ("数据格式操作", self.menu_format),
            ("数据内容清洗", self.menu_cleaning),
            ("统计分析", self.menu_stats),
            ("数据拆分与导出", self.menu_export),
            ("历史记录", self.menu_history),
        ]

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    def ask(self, prompt):
        value = input(prompt).strip()
        if value.lower() == "m":
            raise BackToMain()
        return value

    def ask_int(self, prompt, low, high, default=None):
        while True:
            text = self.ask(prompt)
            if text == "" and default is not None:
                return default
            try:
                value = int(text)
            except ValueError:
                print("输入无效：请输入整数。")
                continue
            if not low <= value <= high:
                print(f"输入无效：请输入 {low} 到 {high} 之间的整数。")
                continue
            return value

    def ask_float(self, prompt, default=None, minimum=None):
        while True:
            text = self.ask(prompt)
            if text == "" and default is not None:
                return default
            try:
                value = float(text)
            except ValueError:
                print("输入无效：请输入数字。")
                continue
            if not math.isfinite(value):
                print("输入无效：数值必须为有限数字。")
                continue
            if minimum is not None and value <= minimum:
                print(f"输入无效：数值必须大于 {minimum}。")
                continue
            return value

    def ask_yes_no(self, prompt, default=True):
        hint = "(Y/n)" if default else "(y/N)"
        while True:
            text = self.ask(f"{prompt} {hint}: ").lower()
            if text == "":
                return default
            if text in ("y", "yes", "是"):
                return True
            if text in ("n", "no", "否"):
                return False
            print("输入无效：请输入 y 或 n。")

    def ask_text(self, prompt, default=None, allow_empty=False):
        while True:
            text = self.ask(prompt)
            if text == "":
                if default is not None:
                    return default
                if allow_empty:
                    return ""
                print("输入不能为空。")
                continue
            return text

    def choose(self, title, options):
        """Show numbered options and return the value of the chosen one."""
        print(title)
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        idx = self.ask_int("请输入编号: ", 1, len(options))
        return options[idx - 1][1]

    @staticmethod
    def candidate_columns(df, numeric=False):
        cols = list(df.columns)
        if numeric:
            cols = [c for c in cols
                    if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
        if not cols:
            raise ValueError("没有符合条件的字段。")
        return cols

    @staticmethod
    def _match_column(cols, text):
        for c in cols:
            if str(c) == text:
                return c
        if text.isdigit():
            idx = int(text)
            if 1 <= idx <= len(cols):
                return cols[idx - 1]
        return None

    def ask_column(self, df, prompt="请选择字段（输入编号或字段名）: ", numeric=False):
        cols = self.candidate_columns(df, numeric)
        self.show_columns(cols)
        while True:
            col = self._match_column(cols, self.ask(prompt))
            if col is not None:
                return col
            print("输入无效：请输入列表中的编号或字段名。")

    def ask_column_list(self, df, prompt):
        cols = self.candidate_columns(df)
        self.show_columns(cols)
        while True:
            tokens = [t.strip() for t in self.ask(prompt).split(",") if t.strip()]
            if not tokens:
                print("输入不能为空。")
                continue
            chosen = []
            ok = True
            for t in tokens:
                col = self._match_column(cols, t)
                if col is None:
                    print(f"输入无效：'{t}' 不是有效的字段编号或名称。")
                    ok = False
                    break
                if col not in chosen:
                    chosen.append(col)
            if ok:
                return chosen

    @staticmethod
    def show_columns(cols):
        for i, c in enumerate(cols, 1):
            print(f"  {i}. {c}")

    def current_df(self):
        if self.current is None or self.current not in self.workbooks:
            raise ValueError("尚未导入数据，请先执行“数据导入”。")
        return self.workbooks[self.current]

    def set_current_df(self, df):
        self.workbooks[self.current] = df

    # ------------------------------------------------------------------
    # Menu framework
    # ------------------------------------------------------------------
    def run_action(self, fn):
        try:
            fn()
        except BackToMain:
            raise
        except Exception as e:
            print(f"操作失败：{e}")

    def submenu(self, title, items):
        while True:
            print(f"\n===== {title} =====")
            for i, (label, _) in enumerate(items, 1):
                print(f"{i}. {label}")
            print("0. 返回主菜单（在任意输入处输入 m 也可直接返回主菜单）")
            choice = self.ask_int("请选择功能编号: ", 0, len(items))
            if choice == 0:
                return
            self.run_action(items[choice - 1][1])

    def print_main_menu(self):
        print("\n======== 命令行数据预处理与分析工具 ========")
        for i, (label, _) in enumerate(self.main_items, 1):
            print(f"{i}. {label}")
        print("0. 退出")
        if self.current:
            print(f"当前工作表：{self.current}")

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具。")
        try:
            while True:
                self.print_main_menu()
                try:
                    choice = self.ask_int("请选择功能编号: ", 0, len(self.main_items))
                except BackToMain:
                    continue
                if choice == 0:
                    print("已退出程序。")
                    break
                try:
                    self.run_action(self.main_items[choice - 1][1])
                except BackToMain:
                    continue
        except (KeyboardInterrupt, EOFError):
            print("\n已退出程序。")

    # ------------------------------------------------------------------
    # 2.1 Data import
    # ------------------------------------------------------------------
    def menu_import(self):
        self.submenu("数据导入", [
            ("选择并导入 Excel 文件（单个或批量工作表）", self.import_file),
            ("切换当前工作表", self.switch_sheet),
            ("查看当前数据元数据", self.show_metadata),
            ("数据预览", self.preview_data),
        ])

    def import_file(self):
        path = self.ask_text("请输入 Excel 文件路径（.xlsx/.xls）: ").strip('"').strip("'")
        names = io_utils.list_sheets(path)
        print(f"该文件共包含 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        mode = self.ask_int("导入方式 1-选择单个工作表 2-批量导入全部: ", 1, 2)
        if mode == 1:
            idx = self.ask_int("请输入工作表编号: ", 1, len(names))
            chosen = [names[idx - 1]]
        else:
            chosen = list(names)
        loaded = io_utils.load_sheets(path, chosen)
        self.workbooks = loaded
        self.current = chosen[0]
        for name in chosen:
            df = loaded[name]
            print(f"已导入工作表 '{name}'：{df.shape[0]} 行 × {df.shape[1]} 列")
        self.history.add("数据导入", f"文件：{path}；工作表：{', '.join(chosen)}")

    def switch_sheet(self):
        if not self.workbooks:
            raise ValueError("尚未导入数据，请先导入。")
        names = list(self.workbooks.keys())
        print("可选工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        idx = self.ask_int("请输入工作表编号: ", 1, len(names))
        self.current = names[idx - 1]
        print(f"当前工作表已切换为 '{self.current}'。")

    def show_metadata(self):
        df = self.current_df()
        print(f"当前工作表：{self.current}；行数 {len(df)}；列数 {df.shape[1]}")
        print(io_utils.build_metadata(df).to_string(index=False))

    def preview_data(self):
        df = self.current_df()
        n = self.ask_int("请输入预览行数（默认 10）: ", 1, 100000, default=10)
        print(io_utils.preview(df, n).to_string())

    # ------------------------------------------------------------------
    # 2.2 Data format operations
    # ------------------------------------------------------------------
    def menu_format(self):
        self.submenu("数据格式操作", [
            ("行转列（按键聚合）", self.row_to_column_action),
            ("列转行（逐行拼接）", self.column_to_row_action),
            ("枚举值替换", self.enum_action),
            ("数值格式化", self.numeric_format_action),
            ("日期标准化（ISO 8601）", self.date_action),
            ("字符串处理", self.string_action),
        ])

    def apply_and_confirm(self, result, operation, summary, replace=True, rule=None):
        print("处理结果预览（前 10 行）：")
        print(result.head(10).to_string())
        if replace and self.ask_yes_no("是否用处理结果替换当前工作表数据?", True):
            self.set_current_df(result)
            print("已替换当前工作表数据。")
        self.history.add(operation, summary, result)
        if rule is not None and self.ask_yes_no("是否将该操作加入导出时的格式规则?", False):
            self.format_rules.append(rule)
            print("已加入导出格式规则。")

    def row_to_column_action(self):
        df = self.current_df()
        key = self.ask_column(df, "请选择聚合键字段（输入编号或字段名）: ")
        value = self.ask_column(df, "请选择值字段（输入编号或字段名）: ")
        if key == value:
            raise ValueError("聚合键字段与值字段不能相同。")
        delimiter = self.choose("请选择分隔符:", DELIMITER_OPTIONS)
        connector = self.ask("中间连接符（可留空）: ")
        prefix = self.ask("前缀文本（可留空）: ")
        suffix = self.ask("后缀文本（可留空）: ")
        result = dp.row_to_column(df, key, value, delimiter=delimiter,
                                  connector=connector, prefix=prefix, suffix=suffix)
        self.apply_and_confirm(result, "行转列",
                               f"键字段 {key}，值字段 {value}，分隔符 {delimiter!r}",
                               replace=False)

    def column_to_row_action(self):
        df = self.current_df()
        cols = self.ask_column_list(df, "请输入要合并的字段编号或名称（逗号分隔）: ")
        mark = self.choose("请选择文本标记方式:", MARK_OPTIONS)
        prefix = self.ask("前缀文本（可留空）: ")
        suffix = self.ask("后缀文本（可留空）: ")
        connector = self.ask("中间连接符（可留空）: ")
        result = dp.column_to_row(df, cols, text_mark=mark, prefix=prefix,
                                  suffix=suffix, connector=connector)
        self.apply_and_confirm(result, "列转行", f"字段 {', '.join(map(str, cols))}，标记 {mark}",
                               replace=False)

    def enum_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择需要替换的字段（输入编号或字段名）: ")
        while True:
            text = self.ask_text("请输入映射规则（格式 key=value，多个用逗号分隔）: ")
            try:
                mapping = dp.parse_mapping(text)
                break
            except ValueError as e:
                print(f"输入无效：{e}")
        result = dp.replace_enum(df, col, mapping)
        self.apply_and_confirm(result, "枚举值替换", f"字段 {col}，映射 {mapping}",
                               rule=(dp.replace_enum, {"column": col, "mapping": mapping}))

    def numeric_format_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择数值字段: ", numeric=True)
        decimals = self.ask_int("请输入小数位数 (0-10，默认 2): ", 0, 10, default=2)
        mode = self.choose("请选择格式化方式:", NUM_FORMAT_OPTIONS)
        result = dp.format_numeric(df, col, decimals=decimals, mode=mode)
        self.apply_and_confirm(result, "数值格式化", f"字段 {col}，小数位 {decimals}，方式 {mode}",
                               rule=(dp.format_numeric,
                                     {"column": col, "decimals": decimals, "mode": mode}))

    def date_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择日期字段: ")
        print("日期输出格式固定为 ISO 8601（YYYY-MM-DD）。")
        result = dp.standardize_dates(df, col)
        self.apply_and_confirm(result, "日期标准化", f"字段 {col}",
                               rule=(dp.standardize_dates, {"column": col}))

    def string_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择文本字段: ")
        mode = self.choose("请选择字符串处理方式:", STRING_OPTIONS)
        result = dp.process_strings(df, col, mode)
        self.apply_and_confirm(result, "字符串处理", f"字段 {col}，方式 {mode}",
                               rule=(dp.process_strings, {"column": col, "mode": mode}))

    # ------------------------------------------------------------------
    # 2.3 Data cleaning
    # ------------------------------------------------------------------
    def menu_cleaning(self):
        self.submenu("数据内容清洗", [
            ("缺失值统计（记录维度）", self.missing_stats_action),
            ("删除缺失值记录", self.delete_missing_action),
            ("缺失值填充（数值字段）", self.fill_missing_action),
            ("IQR 异常值检测", self.iqr_detect_action),
            ("Z-score 标准化与异常标记", self.zscore_action),
            ("异常值处理（标记/截尾/置空/删除）", self.outlier_handle_action),
        ])

    def missing_stats_action(self):
        df = self.current_df()
        summary = dp.missing_summary(df)
        for key, value in summary.items():
            if "比例" in key:
                print(f"{key}：{value:.2%}")
            else:
                print(f"{key}：{value}")
        self.history.add("缺失值统计", f"工作表 {self.current}", pd.DataFrame(
            [{"指标": k, "值": v} for k, v in summary.items()]))

    def delete_missing_action(self):
        df = self.current_df()
        text = self.ask("请输入参与判断的字段（逗号分隔，留空表示全部字段）: ")
        cols = None
        if text:
            cols = [t.strip() for t in text.split(",") if t.strip()]
            for c in cols:
                if c not in df.columns:
                    raise KeyError(f"字段不存在：{c}")
        before = len(df)
        result = dp.delete_missing(df, cols)
        print(f"删除前 {before} 行，删除后 {len(result)} 行，共删除 {before - len(result)} 行。")
        self.apply_and_confirm(result, "删除缺失值", f"字段 {cols or '全部'}")

    def fill_missing_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择需要填充的数值字段: ", numeric=True)
        method = self.choose("请选择填充方式:", FILL_OPTIONS)
        if method is None:
            method = str(self.ask_float("请输入自定义填充值: "))
        result = dp.handle_missing_values_fill(df, col, method)
        self.apply_and_confirm(result, "缺失值填充", f"字段 {col}，方式 {method}")

    def iqr_detect_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择数值字段: ", numeric=True)
        outliers = analysis.detect_outliers_iqr(df, col)
        print(f"IQR 方法检测到 {len(outliers)} 条异常记录。")
        if len(outliers):
            print(outliers.head(10).to_string())
        self.history.add("IQR异常值检测", f"字段 {col}，异常记录 {len(outliers)} 条", outliers)

    def zscore_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择数值字段: ", numeric=True)
        threshold = self.ask_float("请输入 Z-score 阈值（默认 3）: ", default=3.0, minimum=0)
        result = dp.zscore_outliers(df, col, threshold)
        count = int(result[f"{col}_zoutlier"].sum())
        print(f"|Z| > {threshold} 的异常记录共 {count} 条。")
        self.apply_and_confirm(result, "Z-score标准化", f"字段 {col}，阈值 {threshold}")

    def outlier_handle_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择数值字段: ", numeric=True)
        action = self.choose("请选择异常值处理方式:", OUTLIER_OPTIONS)
        result = dp.handle_outliers(df, col, action)
        self.apply_and_confirm(result, "异常值处理", f"字段 {col}，方式 {action}")

    # ------------------------------------------------------------------
    # 2.4 Statistical analysis
    # ------------------------------------------------------------------
    def menu_stats(self):
        self.submenu("统计分析", [
            ("描述性统计（全部字段）", self.descriptive_action),
            ("数值字段频数分布（分箱）", self.distribution_action),
            ("字段相关系数矩阵", self.correlation_action),
        ])

    @staticmethod
    def _flatten_stats(column, kind_label, stats):
        rows = [{"字段": str(column), "指标": "数据类型", "值": kind_label}]
        for key, value in stats.items():
            if isinstance(value, dict):
                for sub_k, sub_v in value.items():
                    rows.append({"字段": str(column), "指标": f"{key}[{sub_k}]", "值": sub_v})
            else:
                rows.append({"字段": str(column), "指标": key, "值": value})
        return rows

    def descriptive_action(self):
        df = self.current_df()
        rows = []
        for col in df.columns:
            kind = analysis.field_kind(df[col])
            try:
                stats = analysis.get_descriptive_stats(df, col)
                rows.extend(self._flatten_stats(col, io_utils.KIND_LABELS[kind], stats))
            except ValueError as e:
                rows.append({"字段": str(col), "指标": "错误", "值": str(e)})
        result = pd.DataFrame(rows)
        print(result.to_string(index=False))
        self.history.add("描述性统计", f"工作表 {self.current}", result)

    def distribution_action(self):
        df = self.current_df()
        col = self.ask_column(df, "请选择数值字段: ", numeric=True)
        bins = self.ask_int("请输入分箱数 (2-100，默认 10): ", 2, 100, default=10)
        method = self.choose("请选择分箱方式:", BIN_OPTIONS)
        result = analysis.frequency_distribution(df, col, bins=bins, method=method)
        print(result.to_string(index=False))
        self.history.add("频数分布", f"字段 {col}，分箱数 {bins}，方式 {method}", result)

    def correlation_action(self):
        df = self.current_df()
        method = self.choose("请选择相关系数方法:", CORR_OPTIONS)
        result = analysis.correlation_matrix(df, method=method).round(4)
        print(result.to_string())
        self.history.add("相关系数", f"方法 {method}", result.reset_index().rename(columns={"index": "字段"}))

    # ------------------------------------------------------------------
    # 2.5 Splitting and export
    # ------------------------------------------------------------------
    def menu_export(self):
        self.submenu("数据拆分与导出", [
            ("按分类字段拆分预览", self.split_preview_action),
            ("导出为多工作表 Excel 文件", self.export_excel_action),
            ("批量导出为 CSV 文件", self.export_csv_action),
            ("查看 / 清空导出格式规则", self.rules_action),
        ])

    def _split(self):
        df = self.current_df()
        field = self.ask_column(df, "请选择分类字段（输入编号或字段名）: ")
        groups = splitter.split_by_field(df, field)
        return field, groups

    def split_preview_action(self):
        field, groups = self._split()
        print(f"字段 '{field}' 共拆分为 {len(groups)} 组：")
        for name, sub in groups.items():
            print(f"  {name}: {len(sub)} 行")
            problems = splitter.check_sheet_name(name)
            if problems:
                print(f"    工作表名称需调整：{'；'.join(problems)}（导出时将自动修正）")

    def make_formatter(self, apply_rules):
        if not apply_rules or not self.format_rules:
            return None
        rules = list(self.format_rules)

        def formatter(sub_df):
            for func, kwargs in rules:
                sub_df = func(sub_df, **kwargs)
            return sub_df
        return formatter

    def export_excel_action(self):
        field, groups = self._split()
        apply_rules = False
        if self.format_rules:
            apply_rules = self.ask_yes_no("是否应用已配置的格式规则?", True)
        formatter = self.make_formatter(apply_rules)
        path = self.ask_text(f"请输入输出 Excel 路径（默认 {DEFAULT_OUTPUT_DIR}/split_result.xlsx）: ",
                             default=f"{DEFAULT_OUTPUT_DIR}/split_result.xlsx")
        mapping = splitter.export_split_excel(groups, path, formatter)
        for key, name in mapping.items():
            if key != name:
                print(f"分组值 '{key}' 已作为工作表名 '{name}' 导出。")
        print(f"已导出 {len(mapping)} 个工作表到：{path}")
        self.history.add("拆分导出Excel", f"字段 {field}，{len(mapping)} 个工作表，文件 {path}")

    def export_csv_action(self):
        field, groups = self._split()
        delimiter = self.choose("请选择 CSV 分隔符:", CSV_DELIMITERS)
        encoding = self.ask_text("请输入编码（默认 utf-8-sig）: ", default="utf-8-sig")
        splitter.validate_encoding(encoding)
        apply_rules = False
        if self.format_rules:
            apply_rules = self.ask_yes_no("是否应用已配置的格式规则?", True)
        formatter = self.make_formatter(apply_rules)
        directory = self.ask_text(f"请输入输出目录（默认 {DEFAULT_OUTPUT_DIR}/csv）: ",
                                  default=f"{DEFAULT_OUTPUT_DIR}/csv")
        files = splitter.export_split_csv(groups, directory, delimiter=delimiter,
                                          encoding=encoding, formatter=formatter)
        print(f"已导出 {len(files)} 个 CSV 文件到目录：{directory}")
        self.history.add("批量导出CSV", f"字段 {field}，{len(files)} 个文件，目录 {directory}")

    def rules_action(self):
        if not self.format_rules:
            print("当前没有已配置的导出格式规则。")
            return
        for i, (func, kwargs) in enumerate(self.format_rules, 1):
            print(f"{i}. {func.__name__} {kwargs}")
        if self.ask_yes_no("是否清空所有导出格式规则?", False):
            self.format_rules = []
            print("已清空导出格式规则。")

    # ------------------------------------------------------------------
    # 2.6 History
    # ------------------------------------------------------------------
    def menu_history(self):
        self.submenu("历史记录", [
            ("查看历史操作记录", self.history_list),
            ("查看某条历史结果", self.history_view),
            ("保存历史结果到目录", self.history_save),
            ("从目录加载历史结果", self.history_load),
        ])

    def history_list(self):
        print(self.history.summary_text())

    def history_view(self):
        if not self.history.records:
            raise ValueError("暂无历史记录。")
        rid = self.ask_int("请输入记录编号: ", 1, len(self.history.records))
        result = self.history.get_result(rid)
        if result is None:
            print("该记录没有结果数据。")
        else:
            print(result.to_string())

    def history_save(self):
        directory = self.ask_text(f"请输入保存目录（默认 {DEFAULT_OUTPUT_DIR}/history）: ",
                                  default=f"{DEFAULT_OUTPUT_DIR}/history")
        path = self.history.save(directory)
        print(f"历史记录已保存到：{path}")

    def history_load(self):
        directory = self.ask_text(f"请输入加载目录（默认 {DEFAULT_OUTPUT_DIR}/history）: ",
                                  default=f"{DEFAULT_OUTPUT_DIR}/history")
        count = self.history.load(directory)
        print(f"已加载 {count} 条历史记录。")
