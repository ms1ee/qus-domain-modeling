"""Interactive command-line interface and session state management."""

import os
from datetime import datetime

import pandas as pd

from src import analysis, data_io, exporter
from src import data_processor as dp
from src.history import HistoryStore
from src.validators import (
    ask_choice,
    ask_column,
    ask_columns,
    ask_int,
    ask_non_empty,
    ask_yes_no,
    parse_index_list,
    read_input,
)

MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
]


def _format_stats(stats):
    """Turn the dict from get_descriptive_stats into readable Chinese text."""
    if "mean" in stats:
        lines = [
            f"均值: {stats['mean']:.4f}",
            f"中位数: {stats['median']:.4f}",
            f"标准差: {stats['std']:.4f}",
            f"极差: {stats['range']:.4f}",
            f"25%分位数(Q1): {stats['quartiles']['25%']:.4f}",
            f"75%分位数(Q3): {stats['quartiles']['75%']:.4f}",
        ]
    else:
        lines = [
            f"唯一值数量: {stats['unique_count']}",
            f"众数: {stats['mode']}",
            "频数与频率:",
        ]
        for key, count in stats["counts"].items():
            lines.append(f"  {key}: {count} ({stats['frequencies'][key]:.2%})")
    return "\n".join(lines)


class ToolkitSession:
    """Holds session state: loaded file, datasets, format rules and history."""

    def __init__(self):
        self.start_time = datetime.now()
        self.history = HistoryStore()
        self.data_file = None
        self.datasets = {}
        self.current_name = None
        self.preview_rows = 5
        self.format_rule = dp.FormatRule()
        self.mapping = None
        self.mapping_source = ""

    # ------------------------------------------------------------ core loop

    def run(self):
        handlers = {
            "1": self.module_import,
            "2": self.module_format,
            "3": self.module_clean,
            "4": self.module_stats,
            "5": self.module_split,
            "h": self.module_history,
        }
        pending = None
        while True:
            raw = pending if pending else self._show_main_menu()
            pending = None
            cmd = raw.strip().lower().lstrip("#")
            if cmd == "q":
                return
            if cmd in ("", "m"):
                continue
            handler = handlers.get(cmd)
            if handler is None:
                print("输入错误：请输入主菜单中列出的功能编号。")
                continue
            pending = handler()

    def _show_main_menu(self):
        print("\n==============================")
        print("   数据预处理与分析工具 主菜单")
        print("==============================")
        for key, label in MAIN_MENU:
            print(f"  {key}. {label}")
        print("  h. 操作历史")
        print("  q. 退出程序")
        print(f"  当前数据集：{self.current_name or '未导入'}")
        return read_input("请选择功能编号：").strip().lower()

    def _read_option(self, title, options):
        print(f"\n===== {title} =====")
        for key, label in options:
            print(f"  {key}. {label}")
        print("  m. 返回主菜单    q. 退出程序    h. 操作历史    #编号. 直接切换模块")
        return read_input("请选择操作：").strip().lower()

    @staticmethod
    def _is_navigation(raw):
        return raw in ("m", "q", "h") or raw.startswith("#")

    def _run_module(self, title, options, actions):
        while True:
            choice = self._read_option(title, options)
            if self._is_navigation(choice):
                return choice
            action = actions.get(choice)
            if action is None:
                print("输入错误：请输入菜单中列出的功能编号。")
                continue
            try:
                action()
            except SystemExit:
                raise
            except Exception as exc:  # keep the session alive on any operation error
                print(f"操作失败：{exc}")

    # ------------------------------------------------------------ helpers

    def _current_df(self):
        if self.current_name is None or self.current_name not in self.datasets:
            raise ValueError("当前没有可用数据集，请先导入数据（数据导入模块）。")
        return self.datasets[self.current_name]

    def _require_data_file(self):
        if self.data_file is None:
            raise ValueError("请先打开 Excel 文件（数据导入 → 打开Excel文件）。")

    def _ask_numeric_column(self, df):
        numeric = [
            c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
        if not numeric:
            raise ValueError("当前数据集没有数值型字段。")
        return ask_column("请选择数值型字段（编号或名称）：", numeric)

    def _record(self, operation, summary, result_text="", result_file=""):
        self.history.add(
            operation_type=operation,
            dataset_name=self.current_name or "",
            summary=summary,
            result_text=result_text,
            result_file=result_file,
        )

    def _show_result(self, df):
        shown = min(self.preview_rows, len(df))
        print(f"\n结果共 {len(df)} 行、{len(df.columns)} 列，预览前 {shown} 行：")
        print(df.head(self.preview_rows).to_string(index=False))

    def _finish(self, operation, result, summary, can_replace=True, save_index=False):
        """Show a result, optionally replace the dataset, optionally save it, and record history."""
        self._show_result(result)
        if can_replace and ask_yes_no("是否将该结果设为当前数据集？", default=False):
            self.datasets[self.current_name] = result
            print("当前数据集已更新。")
        result_file = ""
        if ask_yes_no("是否将结果保存为 Excel 文件？", default=False):
            path = ask_non_empty("请输入保存路径（例如 result.xlsx）：")
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            try:
                result.to_excel(path, index=save_index, engine="openpyxl")
                result_file = os.path.abspath(path)
                print(f"结果已保存到：{result_file}")
            except Exception as exc:
                print(f"保存失败：{exc}")
        self._record(
            operation,
            summary,
            result.head(self.preview_rows).to_string(index=save_index),
            result_file,
        )

    # ------------------------------------------------------------ 1. data import

    def module_import(self):
        options = [
            ("1", "打开Excel文件并识别工作表"),
            ("2", "导入单个工作表"),
            ("3", "批量导入多个工作表"),
            ("4", "切换当前数据集"),
            ("5", "查看数据元数据（字段名/类型/缺失比例）"),
            ("6", "数据预览（前N行）"),
        ]
        actions = {
            "1": self._import_open_file,
            "2": self._import_single_sheet,
            "3": self._import_batch,
            "4": self._import_switch,
            "5": self._import_metadata,
            "6": self._import_preview,
        }
        return self._run_module("数据导入", options, actions)

    def _import_open_file(self):
        path = ask_non_empty("请输入 Excel 文件路径（.xlsx/.xls）：").strip('"').strip("'")
        try:
            data_file = data_io.open_excel_file(path)
        except (OSError, ValueError, ImportError) as exc:
            print(f"文件打开失败：{exc}")
            return
        self.data_file = data_file
        self.datasets = {}
        self.current_name = None
        print(f"文件打开成功，共 {data_file.sheetCount} 个工作表：")
        for ws in data_file.worksheets:
            print(f"  {ws.index + 1}. {ws.name}")
        self._record("数据导入", f"打开文件 {path}，共 {data_file.sheetCount} 个工作表")

    def _ask_sheet_name(self):
        self._require_data_file()
        names = self.data_file.sheet_names()
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        idx = ask_int("请输入工作表编号：", 1, len(names))
        return names[idx - 1]

    def _import_single_sheet(self):
        name = self._ask_sheet_name()
        df = data_io.load_worksheet(self.data_file, name)
        self.datasets[name] = df
        self.current_name = name
        print(f"已导入工作表 '{name}'：{len(df)} 行，{len(df.columns)} 列。")
        self._record("数据导入", f"导入工作表 {name}")

    def _import_batch(self):
        self._require_data_file()
        names = self.data_file.sheet_names()
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        if ask_yes_no("是否导入全部工作表？", default=True):
            selected = names
        else:
            raw = ask_non_empty("请输入要导入的工作表编号（多个用逗号分隔）：")
            try:
                selected = [names[i] for i in parse_index_list(raw, len(names))]
            except ValueError as exc:
                print(f"输入错误：{exc}")
                return
        loaded = data_io.load_worksheets(self.data_file, selected)
        self.datasets.update(loaded)
        self.current_name = selected[0]
        print(f"已批量导入 {len(loaded)} 个工作表：{', '.join(selected)}")
        print(f"当前数据集已设为：{self.current_name}")
        self._record("数据导入", f"批量导入工作表：{', '.join(selected)}")

    def _import_switch(self):
        if not self.datasets:
            raise ValueError("当前没有已导入的数据集。")
        names = list(self.datasets.keys())
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        idx = ask_int("请输入要切换的数据集编号：", 1, len(names))
        self.current_name = names[idx - 1]
        print(f"当前数据集已切换为：{self.current_name}")

    def _import_metadata(self):
        df = self._current_df()
        meta = data_io.get_metadata(df)
        print(f"\n数据集 '{self.current_name}' 元数据（{len(df)} 行）：")
        print(meta.to_string(index=False))
        self._record("数据导入-元数据查看", "查看元数据", meta.to_string(index=False))

    def _import_preview(self):
        df = self._current_df()
        n = ask_int(
            f"请输入预览行数（1-1000，直接回车默认 {self.preview_rows}）：",
            1, 1000, default=self.preview_rows,
        )
        self.preview_rows = n
        print(data_io.preview(df, n).to_string(index=False))

    # ------------------------------------------------------------ 2. format operations

    def module_format(self):
        options = [
            ("1", "行列转换（行转列 / 列转行）"),
            ("2", "枚举值替换（映射表）"),
            ("3", "数值格式化（小数位/百分比/科学计数法）"),
            ("4", "日期标准化"),
            ("5", "字符串处理（大小写/去空格/过滤特殊字符）"),
            ("6", "设置格式规则（用于导出）"),
        ]
        actions = {
            "1": self._fmt_row_column,
            "2": self._fmt_replace_enum,
            "3": self._fmt_numeric,
            "4": self._fmt_date,
            "5": self._fmt_string,
            "6": self._fmt_set_rule,
        }
        return self._run_module("数据格式操作", options, actions)

    def _fmt_row_column(self):
        df = self._current_df()
        mode = ask_choice("请选择转换方式：", {
            "1": "行转列（按关键字段聚合值字段）",
            "2": "列转行（逐行合并为文本）",
        })
        delimiter = read_input("请输入分隔符（直接回车默认为逗号）：") or ","
        prefix = read_input("请输入前缀文本（可留空）：")
        suffix = read_input("请输入后缀文本（可留空）：")
        if mode == "1":
            key = ask_column("请选择聚合关键字段（编号或名称）：", df.columns)
            value = ask_column("请选择值字段（编号或名称）：", df.columns)
            result = dp.row_to_column(df, key, value, delimiter, prefix, suffix)
            summary = f"行转列：关键字段={key}，值字段={value}"
        else:
            columns = ask_columns("请选择参与转换的字段（多个用逗号分隔）：", df.columns)
            connector = read_input("请输入字段名与值之间的连接符（直接回车默认为冒号）：") or ":"
            marking = ask_choice("请选择文本标记方式：", {
                "1": "单引号 '",
                "2": "双引号 \"",
                "3": "不标记",
            })
            marking_mode = {"1": "single", "2": "double", "3": "none"}[marking]
            result = dp.column_to_row(
                df, columns, delimiter, connector, prefix, suffix, marking_mode
            )
            summary = f"列转行：字段={','.join(columns)}，标记={marking_mode}"
        self._finish("数据格式操作-行列转换", result, summary)

    def _fmt_replace_enum(self):
        df = self._current_df()
        if self.mapping is None or ask_yes_no("是否重新加载映射表？", default=False):
            path = ask_non_empty("请输入映射表文件路径（.xlsx/.xls/.csv，第一列原值、第二列新值）：")
            path = path.strip('"').strip("'")
            self.mapping = dp.load_mapping_table(path)
            self.mapping_source = path
            print(f"映射表已加载，共 {len(self.mapping)} 条映射记录。")
        column = ask_column("请选择需要替换枚举值的字段：", df.columns)
        result = df.copy()
        result = dp.replace_enum_values(result, column, self.mapping)
        self._finish(
            "数据格式操作-枚举值替换", result,
            f"字段={column}，映射表={self.mapping_source}",
        )

    def _fmt_numeric(self):
        df = self._current_df()
        numeric = [
            c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
        if not numeric:
            raise ValueError("当前数据集没有数值型字段。")
        columns = ask_columns("请选择需要格式化的数值字段（多个用逗号分隔）：", numeric)
        decimals = ask_int("请输入小数位数（0-10，直接回车默认 2）：", 0, 10, default=2)
        percentage = False
        scientific = False
        style = ask_choice("请选择数值显示方式：", {
            "1": "普通小数",
            "2": "百分比",
            "3": "科学计数法",
        })
        if style == "2":
            percentage = True
        elif style == "3":
            scientific = True
        result = dp.format_numeric(df, columns, decimals, percentage, scientific)
        self._finish(
            "数据格式操作-数值格式化", result,
            f"字段={','.join(columns)}，小数位={decimals}，百分比={percentage}，科学计数={scientific}",
        )

    def _fmt_date(self):
        df = self._current_df()
        columns = ask_columns("请选择需要标准化的日期字段（多个用逗号分隔）：", df.columns)
        date_format = ask_choice("请选择日期格式：", {
            "1": "%Y-%m-%d",
            "2": "%Y/%m/%d",
            "3": "%Y年%m月%d日",
            "4": "%Y%m%d",
        })
        fmt = {"1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日", "4": "%Y%m%d"}[date_format]
        result = dp.standardize_dates(df, columns, fmt)
        self._finish("数据格式操作-日期标准化", result, f"字段={','.join(columns)}，格式={fmt}")

    def _fmt_string(self):
        df = self._current_df()
        columns = ask_columns("请选择需要处理的字段（多个用逗号分隔）：", df.columns)
        mode = ask_choice("请选择字符串处理方式：", {
            "1": "转大写",
            "2": "转小写",
            "3": "首字母大写",
            "4": "去除空格",
            "5": "过滤特殊字符",
        })
        mode_key = {
            "1": "upper", "2": "lower", "3": "title", "4": "strip_spaces", "5": "filter_special",
        }[mode]
        result = dp.process_strings(df, columns, mode_key)
        self._finish("数据格式操作-字符串处理", result, f"字段={','.join(columns)}，方式={mode_key}")

    def _fmt_set_rule(self):
        decimals = ask_int("请输入小数位数（0-10，直接回车默认 2）：", 0, 10, default=2)
        style = ask_choice("请选择数值显示方式：", {
            "1": "普通小数",
            "2": "百分比",
            "3": "科学计数法",
        })
        date_format = ask_choice("请选择日期格式：", {
            "1": "%Y-%m-%d",
            "2": "%Y/%m/%d",
            "3": "%Y年%m月%d日",
            "4": "%Y%m%d",
        })
        date_fmt = {"1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日", "4": "%Y%m%d"}[date_format]
        string_mode = ask_choice("请选择字符串处理模式：", {
            "1": "不处理",
            "2": "转大写",
            "3": "转小写",
            "4": "首字母大写",
            "5": "去除空格",
            "6": "过滤特殊字符",
        })
        string_key = {
            "1": "none", "2": "upper", "3": "lower",
            "4": "title", "5": "strip_spaces", "6": "filter_special",
        }[string_mode]
        self.format_rule = dp.FormatRule(
            decimalPlaces=decimals,
            percentage=(style == "2"),
            scientificNotation=(style == "3"),
            dateFormat=date_fmt,
            stringProcessingMode=string_key,
        )
        print("格式规则已设置，将在数据拆分导出时可选应用。")
        self._record("数据格式操作-设置格式规则", f"小数位={decimals}，字符串模式={string_key}")

    # ------------------------------------------------------------ 3. data cleaning

    def module_clean(self):
        options = [
            ("1", "缺失值统计（按字段与记录）"),
            ("2", "缺失值处理（填充/删除）"),
            ("3", "IQR异常值检测"),
            ("4", "异常值处理（标记/删除/替换）"),
            ("5", "Z-score标准化"),
        ]
        actions = {
            "1": self._clean_missing_stats,
            "2": self._clean_fill_missing,
            "3": self._clean_detect_outliers,
            "4": self._clean_handle_outliers,
            "5": self._clean_zscore,
        }
        return self._run_module("数据内容清洗", options, actions)

    def _clean_missing_stats(self):
        df = self._current_df()
        field_stats, record_stats = dp.missing_value_statistics(df)
        print("\n字段维度缺失统计：")
        print(field_stats.to_string(index=False))
        with_missing = record_stats[record_stats["缺失字段数"] > 0]
        print(f"\n记录维度：共 {len(df)} 条记录，含缺失值的记录 {len(with_missing)} 条。")
        if len(with_missing):
            print("前 10 条含缺失值的记录：")
            print(with_missing.head(10).to_string(index=False))
        self._record(
            "数据内容清洗-缺失值统计",
            f"字段维度统计 {len(field_stats)} 个字段，含缺失记录 {len(with_missing)} 条",
            field_stats.to_string(index=False),
        )

    def _clean_fill_missing(self):
        df = self._current_df()
        method = ask_choice("请选择缺失值处理方式：", {
            "1": "均值填充（数值型）",
            "2": "中位数填充（数值型）",
            "3": "众数填充",
            "4": "向前填充",
            "5": "向后填充",
            "6": "填充为0",
            "7": "删除该字段缺失的记录",
            "8": "删除任一字段存在缺失的记录",
        })
        if method == "8":
            result = dp.drop_missing_rows(df)
            summary = "删除任一字段存在缺失的记录"
        else:
            column = ask_column("请选择需要处理的字段：", df.columns)
            key = {
                "1": "mean", "2": "median", "3": "mode",
                "4": "ffill", "5": "bfill", "6": "zero", "7": "drop",
            }[method]
            result = dp.handle_missing_values_fill(df, column, key)
            summary = f"字段={column}，方法={key}"
        summary += f"，记录数 {len(df)} -> {len(result)}"
        self._finish("数据内容清洗-缺失值处理", result, summary)

    def _clean_detect_outliers(self):
        df = self._current_df()
        column = self._ask_numeric_column(df)
        lower, upper = analysis.iqr_bounds(df, column)
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"\n字段 {column} 的 IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
        print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(df):.2%}）")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string(index=False))
        self._record(
            "数据内容清洗-异常值检测",
            f"字段={column}，异常值 {len(outliers)} 条",
            outliers.head(self.preview_rows).to_string(index=False),
        )

    def _clean_handle_outliers(self):
        df = self._current_df()
        column = self._ask_numeric_column(df)
        mode = ask_choice("请选择异常值处理方式：", {
            "1": "标记（新增异常标记列）",
            "2": "删除异常值所在记录",
            "3": "替换为中位数",
            "4": "截断至IQR边界",
        })
        mode_key = {"1": "mark", "2": "remove", "3": "median", "4": "clip"}[mode]
        result = analysis.handle_outliers(df, column, mode_key)
        self._finish(
            "数据内容清洗-异常值处理", result,
            f"字段={column}，方式={mode_key}，记录数 {len(df)} -> {len(result)}",
        )

    def _clean_zscore(self):
        df = self._current_df()
        column = self._ask_numeric_column(df)
        result = analysis.zscore_normalize(df, column)
        self._finish("数据内容清洗-Z-score标准化", result, f"字段={column}")

    # ------------------------------------------------------------ 4. statistical analysis

    def module_stats(self):
        options = [
            ("1", "描述性统计（数值型/分类型）"),
            ("2", "频数分布（等宽/等频分箱）"),
            ("3", "相关系数矩阵（Pearson/Spearman）"),
        ]
        actions = {
            "1": self._stats_descriptive,
            "2": self._stats_distribution,
            "3": self._stats_correlation,
        }
        return self._run_module("统计分析", options, actions)

    def _stats_descriptive(self):
        df = self._current_df()
        column = ask_column("请选择需要统计的字段：", df.columns)
        stats = analysis.get_descriptive_stats(df, column)
        text = _format_stats(stats)
        print(f"\n字段 {column} 描述性统计：\n{text}")
        self._record("统计分析-描述性统计", f"字段={column}", text)

    def _stats_distribution(self):
        df = self._current_df()
        column = self._ask_numeric_column(df)
        method = ask_choice("请选择分箱方式：", {"1": "等宽分箱", "2": "等频分箱"})
        bins = ask_int("请输入分箱数（2-100，直接回车默认 10）：", 2, 100, default=10)
        method_key = "equal_width" if method == "1" else "equal_frequency"
        result = analysis.frequency_distribution(df, column, method_key, bins)
        self._finish(
            "统计分析-频数分布", result,
            f"字段={column}，方式={method_key}，分箱数={bins}",
            can_replace=False,
        )

    def _stats_correlation(self):
        df = self._current_df()
        numeric = [
            c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
        if len(numeric) < 2:
            raise ValueError("相关系数分析至少需要两个数值型字段。")
        columns = ask_columns("请选择至少两个数值字段（多个用逗号分隔）：", numeric)
        method = ask_choice("请选择相关系数方法：", {"1": "Pearson", "2": "Spearman"})
        method_key = "pearson" if method == "1" else "spearman"
        result = analysis.correlation_matrix(df, columns, method_key)
        self._finish(
            "统计分析-相关系数", result.reset_index(),
            f"字段={','.join(columns)}，方法={method_key}",
            can_replace=False,
        )

    # ------------------------------------------------------------ 5. split & export

    def module_split(self):
        options = [("1", "按字段值拆分并导出为独立Excel文件")]
        actions = {"1": self._split_export}
        return self._run_module("数据拆分与导出", options, actions)

    def _split_export(self):
        df = self._current_df()
        field_name = ask_column("请选择用于拆分的字段：", df.columns)
        base_dir = (
            os.path.dirname(os.path.abspath(self.data_file.filePath))
            if self.data_file is not None else os.getcwd()
        )
        default_dir = os.path.join(base_dir, f"拆分结果_{self.current_name}")
        raw = read_input(f"请输入导出目录（直接回车默认为 {default_dir}）：")
        output_dir = raw.strip('"').strip("'") or default_dir
        use_rule = ask_yes_no("是否应用当前格式规则进行导出？", default=False)
        results = exporter.export_split_files(
            df,
            field_name,
            output_dir,
            self.format_rule if use_rule else None,
            self.mapping if use_rule else None,
        )
        print(f"\n共导出 {len(results)} 个文件：")
        for item in results:
            print(f"  值[{item['value']}] -> 工作表[{item['sheetName']}] -> {item['filePath']}（{item['rowCount']} 行）")
            if item["value"] != item["sheetName"]:
                print("    提示：该值包含非法字符或超长，已自动修正为合法工作表名。")
        self._record(
            "数据拆分与导出",
            f"拆分字段={field_name}，导出文件 {len(results)} 个，目录={output_dir}",
            "\n".join(item["filePath"] for item in results),
        )

    # ------------------------------------------------------------ history

    def module_history(self):
        options = [
            ("1", "查看操作历史记录"),
            ("2", "查看某条记录的结果详情"),
            ("3", "保存历史记录到JSON文件"),
            ("4", "加载历史记录（JSON文件）"),
        ]
        actions = {
            "1": self._history_list,
            "2": self._history_detail,
            "3": self._history_save,
            "4": self._history_load,
        }
        return self._run_module("操作历史", options, actions)

    def _history_list(self):
        records = self.history.records
        if not records:
            print("暂无操作历史记录。")
            return
        for i, record in enumerate(records, 1):
            print(
                f"{i}. [{record.timestamp:%Y-%m-%d %H:%M:%S}] {record.operationType} | "
                f"数据集: {record.datasetName or '-'} | {record.summary}"
            )

    def _history_detail(self):
        records = self.history.records
        if not records:
            print("暂无操作历史记录。")
            return
        idx = ask_int("请输入历史记录编号：", 1, len(records))
        record = records[idx - 1]
        print(f"\n操作类型：{record.operationType}")
        print(f"时间：{record.timestamp:%Y-%m-%d %H:%M:%S}")
        print(f"数据集：{record.datasetName or '-'}")
        print(f"摘要：{record.summary}")
        print(f"结果文件：{record.resultFile or '无'}")
        if record.resultText:
            print("结果内容：")
            print(record.resultText)

    def _history_save(self):
        path = read_input("请输入保存路径（直接回车默认 history.json）：") or "history.json"
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            count = self.history.save(path)
            print(f"已保存 {count} 条历史记录到：{os.path.abspath(path)}")
        except OSError as exc:
            print(f"保存失败：{exc}")

    def _history_load(self):
        path = ask_non_empty("请输入历史记录文件路径（.json）：").strip('"').strip("'")
        try:
            count = self.history.load(path)
            print(f"已加载 {count} 条历史记录。")
        except (OSError, ValueError) as exc:
            print(f"加载失败：{exc}")


def run_app():
    """Create the session and run the interactive program."""
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.width", 200)
    print("欢迎使用命令行数据预处理与分析工具")
    session = ToolkitSession()
    session.run()
    print("感谢使用，再见！")
