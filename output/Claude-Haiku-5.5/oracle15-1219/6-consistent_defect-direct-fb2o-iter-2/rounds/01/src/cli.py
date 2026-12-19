"""Interactive command-line menu system."""

from __future__ import annotations

import codecs
import os

import pandas as pd

import analysis
import data_loader
import data_processor as dp
import exporter
from history import HistoryManager
from utils import (
    JumpRequest,
    ask_choice,
    ask_columns,
    ask_column,
    ask_float,
    ask_int,
    ask_path,
    ask_text,
    ask_yes_no,
    parse_mapping_pairs,
    read_input,
)

MAIN_MENU = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "历史记录",
    "0": "退出程序",
}

DELIMITERS = {
    "1": (",", "逗号 ,"),
    "2": (";", "分号 ;"),
    "3": ("|", "竖线 |"),
    "4": ("\t", "制表符"),
}
QUOTE_OPTIONS = {
    "1": ("none", "不加标记"),
    "2": ("single", "单引号 '"),
    "3": ("double", '双引号 "'),
}
NUMERIC_FORMAT_OPTIONS = {
    "1": ("decimal", "小数格式"),
    "2": ("percent", "百分比格式"),
    "3": ("scientific", "科学计数法"),
}
DATE_OPTIONS = {
    "1": ("date", "ISO 8601 日期 (YYYY-MM-DD)"),
    "2": ("datetime", "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)"),
}
STRING_OPTIONS = {
    "1": ("upper", "转为大写"),
    "2": ("lower", "转为小写"),
    "3": ("title", "首字母大写"),
    "4": ("strip", "去除首尾空格"),
    "5": ("remove_spaces", "去除所有空格"),
    "6": ("filter_special", "过滤特殊字符"),
}
FILL_OPTIONS = {
    "1": ("mean", "均值"),
    "2": ("median", "中位数"),
    "3": ("mode", "众数"),
    "4": ("custom", "自定义值"),
}
OUTLIER_OPTIONS = {
    "1": ("mark", "标记异常值（新增标记列）"),
    "2": ("clip", "截断至 IQR 边界"),
    "3": ("median", "替换为中位数"),
    "4": ("delete", "删除异常记录"),
}
BIN_OPTIONS = {
    "1": ("width", "等宽分箱"),
    "2": ("frequency", "等频分箱"),
}
CORR_OPTIONS = {
    "1": ("pearson", "Pearson"),
    "2": ("spearman", "Spearman"),
}


def choose_option(title: str, options: dict) -> str:
    """Show an option dictionary and return the selected underlying value."""
    print(f"请选择{title}：")
    for key, (_, label) in options.items():
        print(f"  {key}. {label}")
    key = ask_choice("输入序号: ", options.keys())
    return options[key][0]


def _error_text(exc: Exception) -> str:
    return str(exc.args[0]) if exc.args else str(exc)


class App:
    """Application state and menu handlers."""

    def __init__(self) -> None:
        self.workbook: dict = {}
        self.source_path: str | None = None
        self.working_name: str | None = None
        self.df: pd.DataFrame | None = None
        self.preview_rows = 10
        self.format_rules: dict = {}
        self.history = HistoryManager()
        self.submenus = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self) -> None:
        print("欢迎使用命令行数据预处理与分析工具")
        print("提示：在任意菜单输入 #n（n 为 1-6）可直接切换功能，#0 返回主菜单。")
        pending = None
        while True:
            try:
                if pending is None:
                    self._show_main_menu()
                    choice = ask_choice("请选择功能: ", MAIN_MENU.keys())
                    if choice == "0":
                        print("程序已退出，再见！")
                        return
                else:
                    choice = pending
                    pending = None
                self.submenus[choice]()
            except JumpRequest as jump:
                pending = None if jump.target == "0" else jump.target
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                return

    def _show_main_menu(self) -> None:
        print("\n==================== 主菜单 ====================")
        for key, label in MAIN_MENU.items():
            print(f"{key}. {label}")

    def _run_submenu(self, title: str, items: dict, actions: dict) -> None:
        while True:
            print(f"\n==================== {title} ====================")
            for key, label in items.items():
                print(f"{key}. {label}")
            choice = ask_choice("请选择操作: ", items.keys())
            if choice == "0":
                return
            try:
                actions[choice]()
            except (ValueError, KeyError, RuntimeError, OSError, TypeError, IndexError) as exc:
                print(f"操作失败：{_error_text(exc)}")

    def _require_data(self) -> bool:
        if self.df is None:
            print("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
            return False
        return True

    def _commit(self, operation: str, result: pd.DataFrame, summary: str) -> None:
        """Preview a processing result, record it in history and optionally apply it."""
        print("\n处理结果预览：")
        print(result.head(self.preview_rows).to_string(index=False))
        print(f"结果共 {len(result)} 行，{len(result.columns)} 列。")
        entry_id = self.history.record(operation, summary, result)
        if ask_yes_no("是否将该结果作为当前工作数据？", default=True):
            self.df = result.reset_index(drop=True)
            print("已更新当前工作数据。")
        print(f"已记录到历史记录（编号 {entry_id}）。")

    def _print_table(self, df: pd.DataFrame) -> None:
        print(df.to_string(index=False))

    # ------------------------------------------------------------------
    # 1. Data import
    # ------------------------------------------------------------------

    def menu_import(self) -> None:
        items = {
            "1": "导入Excel文件（选择单个工作表）",
            "2": "批量导入全部工作表",
            "3": "查看当前数据元数据",
            "4": "数据预览",
            "5": "切换当前工作表",
            "6": "设置预览行数",
            "0": "返回主菜单",
        }
        actions = {
            "1": self.import_single,
            "2": self.import_batch,
            "3": self.show_metadata,
            "4": self.show_preview,
            "5": self.switch_sheet,
            "6": self.set_preview_rows,
        }
        self._run_submenu("数据导入", items, actions)

    def _ask_file(self):
        path = ask_path("请输入 Excel 文件路径（.xlsx / .xls）: ",
                        must_exist=True, extensions=(".xlsx", ".xls"))
        names = data_loader.list_sheet_names(path)
        print(f"共发现 {len(names)} 个工作表：")
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")
        return path, names

    def _set_working(self, name: str) -> None:
        self.working_name = name
        self.df = self.workbook[name].copy()

    def import_single(self) -> None:
        path, names = self._ask_file()
        if len(names) == 1:
            sheet = names[0]
        else:
            index = ask_int("请输入要导入的工作表序号: ", 1, len(names))
            sheet = names[index - 1]
        self.workbook = data_loader.load_sheets(path, [sheet])
        self.source_path = path
        self._set_working(sheet)
        print(f"已导入工作表“{sheet}”：{len(self.df)} 行，{len(self.df.columns)} 列。")
        self.show_metadata()
        self.show_preview()

    def import_batch(self) -> None:
        path, names = self._ask_file()
        self.workbook = data_loader.load_sheets(path, names)
        self.source_path = path
        for name in names:
            print(f"  {name}: {len(self.workbook[name])} 行，{len(self.workbook[name].columns)} 列")
        self._set_working(names[0])
        print(f"已批量导入 {len(names)} 个工作表，当前工作表为“{names[0]}”。")
        self.show_metadata()

    def show_metadata(self) -> None:
        if not self._require_data():
            return
        meta = data_loader.column_metadata(self.df)
        print(f"\n工作表：{self.working_name}  行数：{len(self.df)}  列数：{len(self.df.columns)}")
        self._print_table(meta)

    def show_preview(self) -> None:
        if not self._require_data():
            return
        preview = data_loader.preview(self.df, self.preview_rows)
        print(f"\n数据预览（前 {len(preview)} 行）：")
        print(preview.to_string())

    def switch_sheet(self) -> None:
        if not self.workbook:
            print("尚未导入任何工作表。")
            return
        names = list(self.workbook.keys())
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")
        index = ask_int("请输入要切换的工作表序号: ", 1, len(names))
        self._set_working(names[index - 1])
        print(f"当前工作表已切换为“{self.working_name}”。")

    def set_preview_rows(self) -> None:
        self.preview_rows = ask_int("请输入预览行数（1-1000）: ", 1, 1000,
                                    default=self.preview_rows)
        print(f"预览行数已设置为 {self.preview_rows}。")

    # ------------------------------------------------------------------
    # 2. Data format operations
    # ------------------------------------------------------------------

    def menu_format(self) -> None:
        items = {
            "1": "行转列（按键聚合）",
            "2": "列转行（逐行合并，逗号分隔）",
            "3": "枚举值替换",
            "4": "数值格式化",
            "5": "日期标准化（ISO 8601）",
            "6": "字符串处理",
            "7": "设置导出用格式化规则",
            "0": "返回主菜单",
        }
        actions = {
            "1": self.row_to_column_action,
            "2": self.column_to_row_action,
            "3": self.replace_enum_action,
            "4": self.numeric_format_action,
            "5": self.date_action,
            "6": self.string_action,
            "7": self.set_format_rules_action,
        }
        self._run_submenu("数据格式操作", items, actions)

    def row_to_column_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        key = ask_column(df, "请选择聚合键字段（序号或名称）: ")
        value = ask_column(df, "请选择值字段（序号或名称）: ")
        delimiter = choose_option("分隔符", DELIMITERS)
        prefix = ask_text("前缀文本（可留空）: ", allow_empty=True, keep_spaces=True)
        suffix = ask_text("后缀文本（可留空）: ", allow_empty=True, keep_spaces=True)
        connector = ask_text("中间连接符（可留空，将插在分隔符之后）: ",
                             allow_empty=True, keep_spaces=True)
        result = dp.row_to_column(df, key, value, delimiter, prefix, suffix, connector)
        summary = f"键={key}, 值={value}, 分隔符={delimiter!r}, 连接符={connector!r}"
        self._commit("行转列", result, summary)

    def column_to_row_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        columns = ask_columns(df, "请选择参与合并的字段（多个用逗号分隔）: ")
        quote = choose_option("文本标记方式", QUOTE_OPTIONS)
        prefix = ask_text("前缀文本（可留空）: ", allow_empty=True, keep_spaces=True)
        suffix = ask_text("后缀文本（可留空）: ", allow_empty=True, keep_spaces=True)
        connector = ask_text("中间连接符（可留空，将插在逗号之后）: ",
                             allow_empty=True, keep_spaces=True)
        result = dp.column_to_row(df, columns, quote, prefix, suffix, connector)
        summary = f"字段={','.join(map(str, columns))}, 标记={quote}, 分隔符=','"
        self._commit("列转行", result, summary)

    def replace_enum_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择要替换的字段: ")
        print("请输入映射关系，格式：原值=新值；多组用分号分隔，每行可输入多组。直接回车结束输入。")
        mapping: dict = {}
        while True:
            line = read_input("映射: ")
            if line == "":
                break
            try:
                mapping.update(parse_mapping_pairs(line))
            except ValueError as exc:
                print(exc)
        if not mapping:
            print("未输入有效映射，已取消。")
            return
        print("当前映射：")
        for key, value in mapping.items():
            print(f"  {key} -> {value}")
        result = dp.replace_enum_values(df, column, mapping)
        changed = int((result[column].astype(str) != df[column].astype(str)).sum())
        print(f"共替换 {changed} 条记录。")
        self._commit("枚举值替换", result, f"字段={column}, 映射={mapping}")

    def numeric_format_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        columns = ask_columns(df, "请选择要格式化的数值字段: ", numeric_only=True)
        decimals = ask_int("小数位数（0-10，默认 2）: ", 0, 10, default=2)
        mode = choose_option("数值格式", NUMERIC_FORMAT_OPTIONS)
        result = dp.format_numeric(df, columns, decimals, mode)
        self._commit("数值格式化", result,
                     f"字段={','.join(map(str, columns))}, 小数位={decimals}, 方式={mode}")

    def date_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择日期字段: ")
        mode = choose_option("日期格式", DATE_OPTIONS)
        result = dp.standardize_dates(df, column, mode)
        self._commit("日期标准化", result, f"字段={column}, 格式={mode}")

    def string_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        columns = ask_columns(df, "请选择要处理的字段（多个用逗号分隔）: ")
        mode = choose_option("字符串处理方式", STRING_OPTIONS)
        result = dp.process_strings(df, columns, mode)
        self._commit("字符串处理", result,
                     f"字段={','.join(map(str, columns))}, 方式={mode}")

    def set_format_rules_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        print("设置导出时应用的格式化规则（直接回车表示不设置）。")
        decimals = ask_int("统一小数位数（0-10，回车跳过）: ", 0, 10, allow_blank=True)
        rules: dict = {}
        if decimals is not None:
            rules["decimals"] = decimals
        if ask_yes_no("是否设置日期标准化？", default=False):
            rules["date_format"] = choose_option("日期格式", DATE_OPTIONS)
            rules["date_columns"] = ask_columns(df, "请选择日期字段（回车跳过）: ",
                                                allow_blank=True)
        if ask_yes_no("是否设置字符串处理？", default=False):
            rules["string_mode"] = choose_option("字符串处理方式", STRING_OPTIONS)
            rules["string_columns"] = ask_columns(df, "请选择字符串字段（回车跳过）: ",
                                                  allow_blank=True)
        self.format_rules = rules
        print("当前导出格式化规则：" + (str(rules) if rules else "无"))

    # ------------------------------------------------------------------
    # 3. Data content cleaning
    # ------------------------------------------------------------------

    def menu_clean(self) -> None:
        items = {
            "1": "缺失值统计（按记录）",
            "2": "删除缺失值记录",
            "3": "缺失值填充（数值字段）",
            "4": "IQR 异常值检测",
            "5": "Z-score 标准化与阈值标记",
            "6": "异常值处理",
            "0": "返回主菜单",
        }
        actions = {
            "1": self.missing_stats_action,
            "2": self.delete_missing_action,
            "3": self.fill_missing_action,
            "4": self.iqr_action,
            "5": self.zscore_action,
            "6": self.outlier_handle_action,
        }
        self._run_submenu("数据内容清洗", items, actions)

    def missing_stats_action(self) -> None:
        if not self._require_data():
            return
        summary = dp.missing_summary(self.df)
        print(f"总记录数：{summary['total_records']}")
        print(f"完整记录数：{summary['complete_records']}")
        print(f"含缺失值记录数：{summary['missing_records']}"
              f"（占比 {summary['missing_record_ratio']:.2%}）")
        print("按记录统计的缺失字段数分布：")
        for missing_count, records in summary["distribution"].items():
            print(f"  缺失 {missing_count} 个字段的记录：{records} 条")

    def delete_missing_action(self) -> None:
        if not self._require_data():
            return
        result = dp.delete_missing_records(self.df)
        removed = len(self.df) - len(result)
        print(f"将删除 {removed} 条含缺失值的记录。")
        self._commit("删除缺失记录", result, f"删除 {removed} 条记录")

    def fill_missing_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择要填充的数值字段: ", numeric_only=True)
        method = choose_option("填充方式", FILL_OPTIONS)
        if method == "custom":
            method = str(ask_float("请输入自定义填充值: "))
        result = dp.handle_missing_values_fill(df, column, method)
        filled = int(df[column].isna().sum() - result[column].isna().sum())
        print(f"共填充 {filled} 个缺失值。")
        self._commit("缺失值填充", result, f"字段={column}, 方式={method}")

    def iqr_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择要检测的数值字段: ", numeric_only=True)
        lower, upper, q1, q3 = analysis.iqr_bounds(df[column])
        print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(df):.2%}）。")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string())
        if ask_yes_no("是否将异常标记列加入当前数据？", default=False):
            result = dp.handle_outliers(df, column, "mark")
            self._commit("IQR异常检测", result, f"字段={column}, 异常数={len(outliers)}")

    def zscore_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择数值字段: ", numeric_only=True)
        threshold = ask_float("请输入 Z-score 阈值（大于 0，常用 3）: ", 0.0, None, default=3.0)
        result = dp.zscore_transform(df, column, threshold)
        flagged = int(result[f"{column}_zscore异常"].sum())
        print(f"|Z-score| > {threshold} 的记录共 {flagged} 条。")
        self._commit("Z-score转换", result, f"字段={column}, 阈值={threshold}")

    def outlier_handle_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择数值字段: ", numeric_only=True)
        action = choose_option("异常值处理方式", OUTLIER_OPTIONS)
        result = dp.handle_outliers(df, column, action)
        self._commit("异常值处理", result, f"字段={column}, 方式={action}")

    # ------------------------------------------------------------------
    # 4. Statistical analysis
    # ------------------------------------------------------------------

    def menu_stats(self) -> None:
        items = {
            "1": "描述性统计",
            "2": "数值字段频数分布",
            "3": "字段相关系数",
            "0": "返回主菜单",
        }
        actions = {
            "1": self.descriptive_action,
            "2": self.distribution_action,
            "3": self.correlation_action,
        }
        self._run_submenu("统计分析", items, actions)

    def descriptive_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        columns = ask_columns(df, "请选择统计字段（多个用逗号分隔，回车为全部）: ",
                              allow_blank=True)
        if not columns:
            columns = list(df.columns)
        for column in columns:
            try:
                stats = analysis.get_descriptive_stats(df, column)
            except ValueError as exc:
                print(f"【{column}】{_error_text(exc)}")
                continue
            self._print_stats(column, stats)

    def _print_stats(self, column, stats: dict) -> None:
        print(f"\n【{column}】")
        if "mean" in stats:
            quartiles = stats["quartiles"]
            print(f"  均值: {stats['mean']:.4f}")
            print(f"  中位数: {stats['median']:.4f}")
            print(f"  标准差: {stats['std']:.4f}")
            print(f"  极差: {stats['range']:.4f}")
            print(f"  25% 分位数: {quartiles['25%']:.4f}")
            print(f"  75% 分位数: {quartiles['75%']:.4f}")
        else:
            print(f"  唯一值数量: {stats['unique_count']}")
            print(f"  众数: {stats['mode']}")
            rows = [{
                "取值": key,
                "频数": stats["counts"][key],
                "频率": f"{stats['frequencies'][key]:.2%}",
            } for key in stats["counts"]]
            print(pd.DataFrame(rows).head(50).to_string(index=False))

    def distribution_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        column = ask_column(df, "请选择数值字段: ", numeric_only=True)
        bins = ask_int("分箱数（2-50，默认 10）: ", 2, 50, default=10)
        method = choose_option("分箱方式", BIN_OPTIONS)
        table = analysis.frequency_distribution(df[column], bins, method)
        print(table.to_string(index=False))
        if ask_yes_no("是否保存到历史记录？", default=True):
            entry_id = self.history.record(
                "频数分布", f"字段={column}, 分箱数={bins}, 方式={method}", table)
            print(f"已保存到历史记录（编号 {entry_id}）。")

    def correlation_action(self) -> None:
        if not self._require_data():
            return
        df = self.df
        columns = ask_columns(df, "请选择至少两个数值字段（逗号分隔）: ", numeric_only=True)
        method = choose_option("相关系数方法", CORR_OPTIONS)
        matrix = analysis.correlation_matrix(df, columns, method)
        print(matrix.round(4).to_string())
        if ask_yes_no("是否保存到历史记录？", default=True):
            entry_id = self.history.record(
                "相关系数", f"字段={','.join(map(str, columns))}, 方法={method}",
                matrix.reset_index().rename(columns={"index": "字段"}))
            print(f"已保存到历史记录（编号 {entry_id}）。")

    # ------------------------------------------------------------------
    # 5. Data splitting and export
    # ------------------------------------------------------------------

    def menu_export(self) -> None:
        items = {
            "1": "按分类字段拆分，导出为单个 Excel（多工作表）",
            "2": "按分类字段拆分，导出为独立 Excel 文件",
            "3": "导出为 CSV（可按字段批量拆分）",
            "4": "当前数据导出为 Excel",
            "0": "返回主菜单",
        }
        actions = {
            "1": self.split_excel_action,
            "2": self.split_files_action,
            "3": self.csv_action,
            "4": self.single_excel_action,
        }
        self._run_submenu("数据拆分与导出", items, actions)

    def _choose_split(self):
        if not self._require_data():
            return None, None
        column = ask_column(self.df, "请选择拆分字段（分类字段）: ")
        groups = exporter.split_by_column(self.df, column)
        names = exporter.build_sheet_names(groups.keys())
        print("拆分结果：")
        for key, sub in groups.items():
            print(f"  {key}: {len(sub)} 行")
            if names[key] != key:
                print(f"    注意：“{key}”不是合法的工作表名，将使用“{names[key]}”。")
        return column, groups

    def _export_rules(self):
        if not self.format_rules:
            return None
        if ask_yes_no("是否应用当前格式化规则？", default=False):
            return self.format_rules
        return None

    def split_excel_action(self) -> None:
        column, groups = self._choose_split()
        if groups is None:
            return
        path = ask_text("请输入输出文件名（如 result.xlsx）: ")
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        rules = self._export_rules()
        mapping = exporter.export_split_excel(groups, path, rules)
        print(f"已导出到 {os.path.abspath(path)}，工作表：{', '.join(mapping.values())}")
        self.history.record("拆分导出Excel", f"字段={column}, 文件={path}")

    def split_files_action(self) -> None:
        column, groups = self._choose_split()
        if groups is None:
            return
        out_dir = ask_text("请输入输出目录: ")
        rules = self._export_rules()
        paths = exporter.export_split_files(groups, out_dir, rules)
        for path in paths:
            print(f"  已生成：{os.path.abspath(path)}")
        self.history.record("拆分导出独立Excel", f"字段={column}, 目录={out_dir}")

    def _ask_encoding(self) -> str:
        while True:
            encoding = ask_text("请输入编码（默认 utf-8-sig，回车使用默认值）: ",
                                allow_empty=True) or "utf-8-sig"
            try:
                codecs.lookup(encoding)
                return encoding
            except LookupError:
                print("不支持的编码，请重新输入（如 utf-8、utf-8-sig、gbk）。")

    def csv_action(self) -> None:
        if not self._require_data():
            return
        delimiter = choose_option("CSV 分隔符", DELIMITERS)
        encoding = self._ask_encoding()
        rules = self._export_rules()
        if ask_yes_no("是否按分类字段拆分后批量导出？", default=False):
            column, groups = self._choose_split()
            if groups is None:
                return
            out_dir = ask_text("请输入输出目录: ")
            paths = exporter.export_csv_groups(groups, out_dir, delimiter, encoding, rules)
            for path in paths:
                print(f"  已生成：{os.path.abspath(path)}")
            self.history.record("批量导出CSV", f"字段={column}, 目录={out_dir}")
        else:
            path = ask_text("请输入输出文件名（如 result.csv）: ")
            if not path.lower().endswith(".csv"):
                path += ".csv"
            exporter.export_csv(self.df, path, delimiter, encoding, rules)
            print(f"已导出到 {os.path.abspath(path)}")
            self.history.record("导出CSV", f"文件={path}")

    def single_excel_action(self) -> None:
        if not self._require_data():
            return
        path = ask_text("请输入输出文件名（如 result.xlsx）: ")
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        rules = self._export_rules()
        exporter.export_excel_single(self.df, path, self.working_name or "Sheet1", rules)
        print(f"已导出到 {os.path.abspath(path)}")
        self.history.record("导出Excel", f"文件={path}")

    # ------------------------------------------------------------------
    # 6. History
    # ------------------------------------------------------------------

    def menu_history(self) -> None:
        items = {
            "1": "查看历史记录列表",
            "2": "查看某条历史结果",
            "3": "加载历史结果为当前工作数据",
            "4": "将当前数据保存到历史记录",
            "5": "导出历史结果到文件",
            "0": "返回主菜单",
        }
        actions = {
            "1": self.history_list_action,
            "2": self.history_view_action,
            "3": self.history_load_action,
            "4": self.history_save_action,
            "5": self.history_export_action,
        }
        self._run_submenu("历史记录", items, actions)

    def history_list_action(self) -> None:
        entries = self.history.list_entries()
        if entries.empty:
            print("暂无历史记录。")
            return
        self._print_table(entries)

    def _ask_entry_id(self) -> int:
        return ask_int("请输入历史记录编号: ", 1)

    def history_view_action(self) -> None:
        entry_id = self._ask_entry_id()
        df = self.history.load_result(entry_id)
        print(f"编号 {entry_id} 的结果（前 {min(self.preview_rows, len(df))} 行，共 {len(df)} 行）：")
        print(df.head(self.preview_rows).to_string(index=False))

    def history_load_action(self) -> None:
        entry_id = self._ask_entry_id()
        df = self.history.load_result(entry_id)
        self.df = df.reset_index(drop=True)
        self.working_name = f"历史记录{entry_id}"
        print(f"已将历史记录 {entry_id} 加载为当前工作数据（{len(self.df)} 行）。")

    def history_save_action(self) -> None:
        if not self._require_data():
            return
        label = ask_text("请输入保存说明（可留空）: ", allow_empty=True, keep_spaces=True)
        entry_id = self.history.record(
            "手动保存", f"工作表={self.working_name}, 说明={label}", self.df)
        print(f"已保存到历史记录（编号 {entry_id}）。")

    def history_export_action(self) -> None:
        entry_id = self._ask_entry_id()
        path = ask_text("请输入导出文件名（.xlsx 或 .csv）: ")
        if not path.lower().endswith((".xlsx", ".csv")):
            path += ".csv"
        self.history.export_result(entry_id, path)
        print(f"已导出到 {os.path.abspath(path)}")
