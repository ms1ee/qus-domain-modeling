"""Interactive command-line application: main menu, sub-menus, operation handlers and session state."""
import os
import re
from dataclasses import asdict
from datetime import datetime
from typing import Optional

import pandas as pd

from analysis import correlation_matrix, detect_outliers_iqr, frequency_distribution, get_descriptive_stats, iqr_bounds
from data_processor import (delete_missing_rows, handle_missing_values_fill, handle_outliers,
                            missing_statistics, zscore_normalize)
from formatter import (apply_formatting_rule, format_numeric, load_mapping_table, process_strings,
                       replace_enum_values, standardize_dates)
from history import OperationHistory
from io_handler import (export_csv, export_excel_groups, list_worksheets, load_worksheet,
                        parse_metadata, preview_rows, split_by_field)
from models import Dataset, FormattingRule, TransformationConfig
from transformer import DELIMITER_NAMES, column_to_row, detect_delimiter, row_to_column
from utils import OUTPUT_DIR, ensure_output_dir, sanitize_file_name, unique_name
from validators import (RECOVERABLE_ERRORS, NavigationRequest, QuitRequest, ask_choice, ask_column,
                        ask_column_list, ask_file_path, ask_float, ask_int, ask_nonempty, ask_text,
                        ask_yes_no, read_input)

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史记录"),
]

DELIMITER_OPTIONS = {"1": "自动识别", "2": "逗号 ,", "3": "分号 ;", "4": "空格", "5": "Tab制表符"}
DELIMITER_VALUES = {"2": ",", "3": ";", "4": " ", "5": "\t"}
MARKING_OPTIONS = {"1": "单引号 '", "2": "双引号 \"", "3": "不标记"}
MARKING_VALUES = {"1": "single", "2": "double", "3": "none"}
STRING_OPTIONS = {"1": "转换为大写", "2": "转换为小写", "3": "首字母大写", "4": "去除所有空格", "5": "过滤特殊字符"}
STRING_VALUES = {"1": "upper", "2": "lower", "3": "title", "4": "strip", "5": "filter"}
ENCODING_OPTIONS = {"1": "utf-8", "2": "utf-8-sig（带BOM，Excel友好）", "3": "gbk"}
ENCODING_VALUES = {"1": "utf-8", "2": "utf-8-sig", "3": "gbk"}


class Session:
    """State of the current interactive session."""

    def __init__(self):
        self.started_at = datetime.now()
        self.datasets = {}
        self.active_name: Optional[str] = None
        self.formatting_rule = FormattingRule()
        self.preview_rows = 10
        self.history = OperationHistory()


class App:
    """Command-line application controller."""

    def __init__(self):
        self.session = Session()
        self.handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------------ main loop
    def show_main_menu(self):
        print("\n==================== 数据预处理与分析工具 ====================")
        for key, label in MAIN_MENU_ITEMS:
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        print("提示：输入 m 返回主菜单；输入 g+编号（如 g3）直接切换功能；输入 q 退出程序。")

    def run(self):
        pending = None
        while True:
            try:
                if pending is None:
                    self.show_main_menu()
                    choice = read_input("请选择功能编号: ")
                    if choice == "0":
                        break
                    if choice not in self.handlers:
                        print("输入无效：请输入主菜单中的编号。")
                        continue
                    pending = choice
                key, pending = pending, None
                self._safe_call(self.handlers[key])
            except NavigationRequest as nav:
                pending = None if nav.target == "main" else nav.target
            except QuitRequest:
                break
            except (EOFError, KeyboardInterrupt):
                break
        print("程序已退出，感谢使用。")

    @staticmethod
    def _safe_call(func):
        try:
            func()
        except RECOVERABLE_ERRORS as exc:
            print(f"操作失败：{exc}")

    def _run_submenu(self, title: str, options: dict):
        while True:
            print(f"\n-------------------- {title} --------------------")
            for key, (label, _) in options.items():
                print(f"  {key}. {label}")
            print("  0. 返回主菜单")
            choice = read_input("请选择子功能编号: ")
            if choice == "0":
                return
            if choice not in options:
                print("输入无效：请输入菜单中的编号。")
                continue
            self._safe_call(options[choice][1])

    # ------------------------------------------------------------------ dataset helpers
    def require_dataset(self) -> Optional[Dataset]:
        datasets = self.session.datasets
        if not datasets:
            print("尚未导入数据，请先执行“数据导入”。")
            return None
        if len(datasets) > 1:
            names = list(datasets)
            options = {"0": f"保持当前数据集（{self.session.active_name}）"}
            for index, name in enumerate(names, 1):
                ds = datasets[name]
                options[str(index)] = f"{name}（{ds.row_count}行×{ds.column_count}列）"
            choice = ask_choice("请选择要操作的数据集: ", options)
            if choice != "0":
                self.session.active_name = names[int(choice) - 1]
        return datasets[self.session.active_name]

    def store_result(self, op_name: str, df: pd.DataFrame, params: dict, summary: str):
        base = self.session.active_name
        new_name = unique_name(self.session.datasets, f"{base}_{op_name}")
        self.session.datasets[new_name] = Dataset(new_name, df)
        self.session.active_name = new_name
        self.session.history.record(op_name, params, summary, df)
        print(summary)
        print(f"已生成新数据集「{new_name}」：{len(df)} 行 × {df.shape[1]} 列")
        print(preview_rows(df, self.session.preview_rows).to_string(index=False))

    # ------------------------------------------------------------------ 1. data import
    def menu_import(self):
        print("\n-------------------- 数据导入 --------------------")
        path = ask_file_path("请输入Excel文件路径(.xlsx/.xls): ")
        sheets = list_worksheets(path)
        print(f"工作簿共包含 {len(sheets)} 个工作表：")
        for index, name in enumerate(sheets, 1):
            print(f"  {index}. {name}")

        while True:
            selection = ask_nonempty("请输入要导入的工作表编号(多个用逗号分隔，输入 all 批量导入): ")
            if selection.lower() == "all":
                chosen = list(sheets)
                break
            tokens = [t.strip() for t in re.split(r"[,，]", selection) if t.strip()]
            try:
                indices = [int(t) for t in tokens]
            except ValueError:
                print("输入无效：请输入工作表编号。")
                continue
            if not indices or any(i < 1 or i > len(sheets) for i in indices):
                print(f"输入超出范围：请输入 1 到 {len(sheets)} 之间的编号。")
                continue
            chosen = [sheets[i - 1] for i in dict.fromkeys(indices)]
            break

        preview_n = ask_int(f"请输入预览行数(默认 {self.session.preview_rows}，范围 1-1000): ",
                            default=self.session.preview_rows, min_value=1, max_value=1000)
        self.session.preview_rows = preview_n

        loaded = []
        for name in chosen:
            df = load_worksheet(path, name)
            ds_name = unique_name(self.session.datasets, name)
            self.session.datasets[ds_name] = Dataset(ds_name, df)
            loaded.append(ds_name)
        self.session.active_name = loaded[0]

        for ds_name in loaded:
            ds = self.session.datasets[ds_name]
            print(f"\n[{ds_name}] 行数: {ds.row_count}，列数: {ds.column_count}")
            print("字段元数据：")
            print(parse_metadata(ds.df).to_string(index=False))
            print(f"前 {preview_n} 行预览：")
            print(preview_rows(ds.df, preview_n).to_string(index=False))

        self.session.history.record("数据导入", {"file": path, "sheets": chosen},
                                    f"导入 {len(loaded)} 个工作表")

    # ------------------------------------------------------------------ 2. format operations
    def menu_format(self):
        self._run_submenu("数据格式操作", {
            "1": ("行转列（聚合）", self.op_row_to_column),
            "2": ("列转行（逐行拆分）", self.op_column_to_row),
            "3": ("枚举值替换", self.op_value_mapping),
            "4": ("数值格式化", self.op_numeric_format),
            "5": ("日期标准化", self.op_date_standardize),
            "6": ("字符串处理", self.op_string_process),
        })

    def op_row_to_column(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        keys = ask_column_list("请输入聚合关键字段(多个用逗号分隔，可输入字段名或编号): ", df)
        value_col = ask_column("请选择要合并的值字段: ", df)
        if value_col in keys:
            print("值字段不能与聚合关键字段相同，请重新操作。")
            return
        connector = ask_text("请输入中间连接符(如 ', '，可留空): ")
        prefix = ask_text("请输入前缀文本(可留空): ")
        suffix = ask_text("请输入后缀文本(可留空): ")
        config = TransformationConfig(mode="row_to_column", connector=connector, prefix=prefix, suffix=suffix)
        result = row_to_column(df, keys, value_col, connector, prefix, suffix)
        params = {**asdict(config), "keys": keys, "value": value_col}
        self.store_result("行转列", result, params,
                          f"行转列完成：按 {keys} 聚合字段 {value_col}，共 {len(result)} 组")

    def op_column_to_row(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择要按行拆分的字段: ", df)
        delimiter_key = ask_choice("请选择分隔符: ", DELIMITER_OPTIONS)
        if delimiter_key == "1":
            delimiter = detect_delimiter(df[col])
            print(f"自动识别分隔符：{DELIMITER_NAMES[delimiter]}")
        else:
            delimiter = DELIMITER_VALUES[delimiter_key]
        connector = ask_text("请输入中间连接符(如 ', '，可留空): ")
        prefix = ask_text("请输入前缀文本(可留空): ")
        suffix = ask_text("请输入后缀文本(可留空): ")
        marking = MARKING_VALUES[ask_choice("请选择文本标记方式: ", MARKING_OPTIONS)]
        config = TransformationConfig(mode="column_to_row", delimiter=delimiter, connector=connector,
                                      prefix=prefix, suffix=suffix, text_marking=marking)
        result = column_to_row(df, col, delimiter, connector, prefix, suffix, marking)
        self.store_result("列转行", result, {**asdict(config), "column": col},
                          f"列转行完成：字段 {col} 拆分为 {len(result)} 行")

    def op_value_mapping(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择要替换取值的字段: ", df)
        mapping_path = ask_file_path("请输入映射表文件路径(首行为表头，第一列原值，第二列新值；.xlsx/.xls/.csv): ",
                                     extensions=(".xlsx", ".xls", ".csv"))
        mapping = load_mapping_table(mapping_path)
        result = replace_enum_values(df, col, mapping)
        changed = int((result[col].astype(str) != df[col].astype(str)).sum())
        self.store_result("枚举替换", result, {"column": col, "mapping": mapping_path},
                          f"字段 {col} 共替换 {changed} 处取值")

    def op_numeric_format(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        cols = ask_column_list("请选择要格式化的数值字段(多个用逗号分隔): ", df, numeric_only=True)
        decimals = ask_int("请输入小数位数(0-10，默认2): ", default=2, min_value=0, max_value=10)
        percent = ask_yes_no("是否转换为百分比显示? (y/n): ")
        scientific = False
        if not percent:
            scientific = ask_yes_no("是否使用科学计数法显示? (y/n): ")
        result = format_numeric(df, cols, decimals, percent, scientific)
        rule = self.session.formatting_rule
        rule.decimal_places = decimals
        rule.percentage = percent
        rule.scientific_notation = scientific
        params = {"columns": cols, "decimal_places": decimals, "percentage": percent, "scientific": scientific}
        self.store_result("数值格式化", result, params, f"数值格式化完成：字段 {cols}")

    def op_date_standardize(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择日期字段: ", df)
        key = ask_choice("请选择日期格式: ", {"1": "ISO 8601（YYYY-MM-DD）", "2": "自定义格式"})
        if key == "1":
            fmt = "ISO"
        else:
            while True:
                fmt = ask_nonempty("请输入自定义格式(如 %Y/%m/%d，%d.%m.%Y): ")
                try:
                    datetime(2000, 1, 1, 12, 0).strftime(fmt)
                    break
                except ValueError:
                    print("输入无效：日期格式不正确，请重新输入。")
        result = standardize_dates(df, col, fmt)
        self.session.formatting_rule.date_format = fmt
        self.store_result("日期标准化", result, {"column": col, "format": fmt},
                          f"日期标准化完成：字段 {col}，格式 {fmt}")

    def op_string_process(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择要处理的字段: ", df)
        mode = STRING_VALUES[ask_choice("请选择字符串处理方式: ", STRING_OPTIONS)]
        result = process_strings(df, col, mode)
        self.session.formatting_rule.string_processing_mode = mode
        self.store_result("字符串处理", result, {"column": col, "mode": mode},
                          f"字符串处理完成：字段 {col}，方式 {mode}")

    # ------------------------------------------------------------------ 3. cleaning
    def menu_clean(self):
        self._run_submenu("数据内容清洗", {
            "1": ("缺失值统计", self.op_missing_stats),
            "2": ("缺失值处理（删除/填充）", self.op_missing_handle),
            "3": ("IQR异常值检测与处理", self.op_outlier),
            "4": ("Z-score标准化与阈值检测", self.op_zscore),
        })

    def op_missing_stats(self):
        ds = self.require_dataset()
        if ds is None:
            return
        field_df, summary = missing_statistics(ds.df)
        print("字段维度缺失统计：")
        print(field_df.to_string(index=False))
        print(f"记录维度：共 {summary['记录总数']} 条，含缺失值记录 {summary['含缺失值记录数']} 条，"
              f"占比 {summary['含缺失值记录占比']:.2%}")
        self.session.history.record("缺失值统计", {"dataset": ds.name},
                                    f"记录总数 {summary['记录总数']}，含缺失记录 {summary['含缺失值记录数']}",
                                    field_df)

    def op_missing_handle(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        key = ask_choice("请选择缺失值处理方式: ", {"1": "删除含缺失值的记录", "2": "填充缺失值"})
        if key == "1":
            cols = ask_column_list("请输入判断缺失的字段(多个用逗号分隔，直接回车表示全部字段): ",
                                   df, allow_empty=True)
            result = delete_missing_rows(df, cols or None)
            removed = len(df) - len(result)
            self.store_result("缺失值删除", result, {"columns": cols or "全部"},
                              f"缺失值删除完成：共删除 {removed} 条记录")
        else:
            col = ask_column("请选择要填充的字段: ", df)
            method_key = ask_choice("请选择填充方式: ", {"1": "均值（仅数值型）", "2": "中位数（仅数值型）",
                                                       "3": "众数", "4": "自定义值"})
            if method_key == "4":
                method = ask_nonempty("请输入自定义填充值: ")
            else:
                method = {"1": "mean", "2": "median", "3": "mode"}[method_key]
            result = handle_missing_values_fill(df, col, method)
            filled = int(df[col].isna().sum() - result[col].isna().sum())
            self.store_result("缺失值填充", result, {"column": col, "method": method},
                              f"缺失值填充完成：字段 {col}，共填充 {filled} 处")

    def op_outlier(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择数值字段进行IQR异常值检测: ", df, numeric_only=True)
        lower, upper = iqr_bounds(df, col)
        outliers = detect_outliers_iqr(df, col)
        print(f"IQR下界: {lower:.4f}，上界: {upper:.4f}，异常值数量: {len(outliers)}")
        if not outliers.empty:
            print("异常值记录（前10条）：")
            print(outliers.head(10).to_string())
        key = ask_choice("请选择异常值处理方式: ", {"1": "仅标记异常值", "2": "截断至IQR边界",
                                                   "3": "替换为缺失值", "4": "替换为中位数"})
        if key == "1":
            result = handle_outliers(df, col, action="mark")
            params = {"column": col, "action": "mark"}
        else:
            replace_method = {"2": "clip", "3": "missing", "4": "median"}[key]
            result = handle_outliers(df, col, action="replace", replace_method=replace_method)
            params = {"column": col, "action": "replace", "method": replace_method}
        self.store_result("异常值处理", result, params,
                          f"异常值处理完成：字段 {col}，检测到 {len(outliers)} 个异常值")

    def op_zscore(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择数值字段进行Z-score标准化: ", df, numeric_only=True)
        threshold = ask_float("请输入Z-score阈值(大于0，默认3): ", default=3.0, min_value=0.0)
        if threshold <= 0:
            print("阈值必须大于0，请重新操作。")
            return
        result = zscore_normalize(df, col, threshold)
        flagged = int((result[f"{col}_Z异常"] == "是").sum())
        self.store_result("Z分数标准化", result, {"column": col, "threshold": threshold},
                          f"Z-score标准化完成：字段 {col}，阈值 {threshold}，超过阈值 {flagged} 条")

    # ------------------------------------------------------------------ 4. statistics
    def menu_stats(self):
        self._run_submenu("统计分析", {
            "1": ("描述性统计", self.op_descriptive),
            "2": ("频数分布（分箱）", self.op_distribution),
            "3": ("相关系数分析", self.op_correlation),
        })

    @staticmethod
    def _stats_frame(stats: dict) -> pd.DataFrame:
        if "mean" in stats:
            quartiles = stats["quartiles"]
            return pd.DataFrame({
                "统计指标": ["均值", "中位数", "标准差", "极差", "25%分位数", "75%分位数"],
                "数值": [round(stats["mean"], 4), round(stats["median"], 4), round(stats["std"], 4),
                         round(stats["range"], 4), round(quartiles["25%"], 4), round(quartiles["75%"], 4)],
            })
        keys = list(stats["counts"].keys())
        return pd.DataFrame({
            "取值": keys,
            "频数": [stats["counts"][k] for k in keys],
            "频率": [round(stats["frequencies"][k], 4) for k in keys],
        })

    def op_descriptive(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择要分析的字段: ", df)
        stats = get_descriptive_stats(df, col)
        frame = self._stats_frame(stats)
        print(f"字段 {col} 的描述性统计：")
        print(frame.to_string(index=False))
        if "mean" not in stats:
            print(f"众数: {stats['mode']}，唯一值数量: {stats['unique_count']}")
        self.session.history.record("描述性统计", {"column": col}, f"字段 {col} 描述性统计", frame)

    def op_distribution(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择数值字段: ", df, numeric_only=True)
        key = ask_choice("请选择分箱方式: ", {"1": "等宽分箱", "2": "等频分箱"})
        method = "width" if key == "1" else "frequency"
        bins = ask_int("请输入分箱数量(2-100，默认10): ", default=10, min_value=2, max_value=100)
        distribution = frequency_distribution(df, col, method, bins)
        print(f"字段 {col} 的频数分布：")
        print(distribution.to_string(index=False))
        self.session.history.record("频数分布", {"column": col, "method": method, "bins": bins},
                                    f"字段 {col} 频数分布，{len(distribution)} 个区间", distribution)

    def op_correlation(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        cols = ask_column_list("请选择至少两个数值字段(多个用逗号分隔): ", df, numeric_only=True)
        if len(cols) < 2:
            print("相关系数分析至少需要选择两个数值字段。")
            return
        key = ask_choice("请选择相关系数方法: ", {"1": "Pearson", "2": "Spearman"})
        method = "pearson" if key == "1" else "spearman"
        matrix = correlation_matrix(df, cols, method)
        result = matrix.copy()
        result.insert(0, "字段", matrix.index)
        print(f"{method.capitalize()} 相关系数矩阵：")
        print(result.to_string(index=False))
        self.session.history.record("相关系数分析", {"columns": cols, "method": method},
                                    f"{method} 相关系数分析，字段 {cols}", result)

    # ------------------------------------------------------------------ 5. split & export
    def menu_export(self):
        self._run_submenu("数据拆分与导出", {
            "1": ("按分类字段拆分并导出Excel", self.op_split_export),
            "2": ("批量导出CSV", self.op_batch_csv),
        })

    def op_split_export(self):
        ds = self.require_dataset()
        if ds is None:
            return
        df = ds.df
        col = ask_column("请选择用于拆分的分类字段: ", df)
        groups = split_by_field(df, col)
        rule = self.session.formatting_rule
        apply_rule = ask_yes_no("是否应用已配置的格式化规则? (y/n): ")
        if apply_rule:
            if rule.is_empty():
                print("尚未配置格式化规则，将按原始数据导出。")
            else:
                groups = {key: apply_formatting_rule(frame, rule) for key, frame in groups.items()}
        out_dir = ensure_output_dir()
        file_path = os.path.join(out_dir, sanitize_file_name(f"{ds.name}_按{col}拆分") + ".xlsx")
        export_excel_groups(groups, file_path)
        summary = f"已按字段 {col} 拆分为 {len(groups)} 个工作表"
        print(f"{summary}，文件路径：{file_path}")
        self.session.history.record("数据拆分导出", {"column": col, "apply_formatting": apply_rule},
                                    summary, saved_path=file_path)

    def op_batch_csv(self):
        if not self.session.datasets:
            print("尚未导入数据，请先执行“数据导入”。")
            return
        scope = ask_choice("请选择导出范围: ", {"1": "当前数据集", "2": "所有已加载数据集"})
        if scope == "1":
            ds = self.require_dataset()
            if ds is None:
                return
            targets = [ds]
        else:
            targets = list(self.session.datasets.values())
        delimiter = ask_text("请输入分隔符(默认逗号，输入 \\t 表示Tab): ", default=",")
        if len(delimiter) != 1:
            print("输入无效：分隔符必须为单个字符。")
            return
        encoding = ENCODING_VALUES[ask_choice("请选择文件编码: ", ENCODING_OPTIONS)]
        apply_rule = ask_yes_no("是否应用已配置的格式化规则? (y/n): ")
        rule = self.session.formatting_rule
        out_dir = ensure_output_dir()
        files = []
        for ds in targets:
            frame = ds.df
            if apply_rule and not rule.is_empty():
                frame = apply_formatting_rule(frame, rule)
            path = os.path.join(out_dir, sanitize_file_name(ds.name) + ".csv")
            export_csv(frame, path, delimiter, encoding)
            files.append(path)
        summary = f"批量导出 {len(files)} 个CSV文件"
        print(summary)
        for path in files:
            print(f"  {path}")
        self.session.history.record("批量导出CSV",
                                    {"delimiter": delimiter, "encoding": encoding, "apply_formatting": apply_rule},
                                    summary)

    # ------------------------------------------------------------------ 6. history
    def menu_history(self):
        self._run_submenu("操作历史记录", {
            "1": ("查看历史记录", self.hist_view),
            "2": ("查看某条记录的结果", self.hist_show_result),
            "3": ("保存历史记录到文件", self.hist_save),
            "4": ("加载历史记录文件", self.hist_load),
        })

    def hist_view(self):
        self.session.history.display()

    def hist_show_result(self):
        entries = self.session.history.entries
        if not entries:
            print("暂无历史记录。")
            return
        index = ask_int(f"请输入历史记录编号(1-{len(entries)}): ", min_value=1, max_value=len(entries))
        entry = entries[index - 1]
        if not entry.saved_path or not os.path.exists(entry.saved_path):
            print("该记录没有可用的结果文件。")
            return
        frame = pd.read_csv(entry.saved_path, encoding="utf-8-sig")
        print(f"历史记录 {index} 的结果（前 {self.session.preview_rows} 行）：")
        print(frame.head(self.session.preview_rows).to_string(index=False))

    def hist_save(self):
        default_path = os.path.join(OUTPUT_DIR, "history.json")
        path = ask_text(f"请输入保存路径(默认 {default_path}): ", default=default_path)
        self.session.history.save(path)
        print(f"历史记录已保存至：{path}")

    def hist_load(self):
        path = ask_file_path("请输入历史记录文件路径(.json): ", extensions=(".json",))
        count = self.session.history.load(path)
        print(f"已加载 {count} 条历史记录。")
