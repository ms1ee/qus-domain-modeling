"""命令行交互界面：主菜单、功能子菜单与状态管理。"""
import os

import pandas as pd

import analysis
import data_loader as loader
import data_processor as dp
import splitter
from data_loader import DEFAULT_PREVIEW_ROWS
from history import OperationHistory
from ui import (
    ExitRequest,
    HistoryRequest,
    MainMenuRequest,
    NavigationSignal,
    SectionJump,
    ask_choice,
    ask_column,
    ask_file_path,
    ask_float,
    ask_int,
    ask_multi_option,
    ask_option,
    ask_raw_text,
    ask_text,
    ask_yes_no,
)

DEFAULT_HISTORY_FILE = "operation_history.json"
DEFAULT_RESULT_DIR = "results"
DEFAULT_OUTPUT_DIR = "output"
HISTORY_SECTION = "history"

BANNER = (
    "==============================================\n"
    "      命令行数据预处理与分析工具\n"
    "==============================================\n"
    "提示：任意输入处可输入 m 返回主菜单、h 查看操作历史、q 退出；\n"
    "      菜单中可输入 s1~s5 直接切换到对应功能模块。"
)
MAIN_MENU_ITEMS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析",
                   "数据拆分与导出", "操作历史", "退出程序"]
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}

DELIMITER_OPTIONS = [("auto", "自动识别"), (",", "逗号 ,"), (";", "分号 ;"),
                     (" ", "空格"), ("\t", "制表符 Tab")]
QUOTE_OPTIONS = [("none", "不加文本标记"), ("double", "双引号 \"文本\""),
                 ("single", "单引号 '文本'"), ("double_if_needed", "仅在必要时加双引号")]
MISSING_OPTIONS = [("mean", "均值填充"), ("median", "中位数填充"), ("mode", "众数填充"),
                   ("zero", "零值填充"), ("constant", "指定常量填充"), ("ffill", "前向填充"),
                   ("bfill", "后向填充"), ("drop", "删除含缺失值的记录")]
OUTLIER_HANDLING_OPTIONS = [("mark", "标记异常值（新增标记列）"), ("remove", "删除异常记录"),
                            ("clip", "截断至上下界"), ("median", "替换为中位数"),
                            ("nan", "替换为空值")]
NUMERIC_FORMAT_OPTIONS = [("decimal", "小数位数格式化"), ("percent", "百分比格式"),
                          ("scientific", "科学计数法")]
STRING_OPTIONS = [("upper", "转为大写"), ("lower", "转为小写"), ("title", "首字母大写"),
                  ("strip", "去除首尾空格"), ("remove_spaces", "去除所有空白字符"),
                  ("filter_special", "过滤特殊字符")]
RULE_HANDLING_OPTIONS = [("apply", "应用到当前工作数据"),
                         ("save", "保存为导出时应用的格式规则"),
                         ("cancel", "取消")]


def _ask_numeric_column(df, prompt):
    numeric = analysis.numeric_columns(df)
    if not numeric:
        raise ValueError("当前数据没有数值字段")
    return ask_option(prompt, [(c, str(c)) for c in numeric])


class App:
    """命令行应用：维护当前文件、工作表、工作数据、格式规则与操作历史。"""

    def __init__(self):
        self.file_info = None
        self.sheet_names = []
        self.sheet_data = {}
        self.current_sheet = None
        self.df = None
        self.formatting_rules = []
        self.preview_rows = DEFAULT_PREVIEW_ROWS
        self.history = OperationHistory(max_entries=100, results_dir=DEFAULT_RESULT_DIR)

    # ------------------------------------------------------------ 框架

    def run(self):
        print(BANNER)
        section = None
        while True:
            try:
                if section is None:
                    section = self._main_menu()
                if section == HISTORY_SECTION:
                    self.history_menu()
                else:
                    self.run_section(section)
                section = None
            except SectionJump as jump:
                section = jump.section
            except HistoryRequest:
                section = HISTORY_SECTION
            except MainMenuRequest:
                section = None
            except ExitRequest:
                print("已退出程序，再见！")
                return
            except (EOFError, KeyboardInterrupt):
                print("\n已退出程序，再见！")
                return

    def _main_menu(self):
        print("\n========== 主菜单 ==========")
        choice = ask_choice(MAIN_MENU_ITEMS, prompt="请选择功能编号")
        if choice == 7:
            raise ExitRequest()
        if choice == 6:
            return HISTORY_SECTION
        return choice

    def run_section(self, section):
        handlers = {
            1: self.import_menu,
            2: self.format_menu,
            3: self.clean_menu,
            4: self.stats_menu,
            5: self.export_menu,
        }
        handlers[section]()

    def _submenu(self, title, items):
        while True:
            print(f"\n---------- {title} ----------")
            labels = [label for label, _ in items] + ["返回主菜单"]
            choice = ask_choice(labels)
            if choice == len(labels):
                return
            self._safe(items[choice - 1][1])

    def _safe(self, func, *args):
        try:
            return func(*args)
        except (NavigationSignal, EOFError):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")
            return None

    def _require_file(self):
        if self.file_info is None:
            raise ValueError("请先在【数据导入】中导入 Excel 文件")

    def _require_df(self):
        if self.df is None:
            raise ValueError("当前没有可用数据，请先在【数据导入】中选择工作表")
        return self.df

    def _activate_sheet(self, name):
        if name not in self.sheet_data:
            self.sheet_data[name] = loader.read_worksheet(self.file_info.filePath, name)
        self.current_sheet = name
        self.df = self.sheet_data[name].copy()
        print(f"当前工作表：{name}，{len(self.df)} 行 × {len(self.df.columns)} 列")

    def _export_base_name(self):
        stem = os.path.splitext(self.file_info.fileName)[0] if self.file_info else "data"
        return f"{stem}_{self.current_sheet}" if self.current_sheet else stem

    def _review_and_commit(self, result, operation):
        print(f"\n【{operation}】结果预览（共 {len(result)} 行、{len(result.columns)} 列）：")
        print(result.head(self.preview_rows).to_string())
        if ask_yes_no("是否将该结果设为当前工作数据", default=True):
            self.df = result
            print("已更新当前工作数据。")
        else:
            print("未更新当前工作数据，结果仅记入操作历史。")
        self.history.add(operation,
                         f"{operation}：{len(result)} 行 × {len(result.columns)} 列",
                         result)

    def _apply_formatting(self, rule, label):
        df = self._require_df()
        preview = dp.apply_formatting_rules(df, [rule])
        print(f"\n【{label}】格式化预览：")
        print(preview.head(self.preview_rows).to_string())
        choice = ask_option("请选择处理方式", RULE_HANDLING_OPTIONS)
        if choice == "apply":
            self.df = preview
            self.history.add(label, f"{label}：已应用到工作数据", preview)
            print("已应用到当前工作数据。")
        elif choice == "save":
            self.formatting_rules.append(rule)
            self.history.add(label, f"{label}：已保存为格式规则", None)
            print(f"已保存格式规则，当前共 {len(self.formatting_rules)} 条（导出时生效）。")
        else:
            print("已取消。")

    def _prepare_export_frame(self, df):
        if self.formatting_rules and ask_yes_no(
                f"是否在导出时应用已配置的 {len(self.formatting_rules)} 条格式规则", default=True):
            return dp.apply_formatting_rules(df, self.formatting_rules)
        return df

    @staticmethod
    def _describe_rule(rule):
        kind = rule["type"]
        column = rule["column"]
        if kind == "enum":
            return f"枚举替换 字段[{column}]，映射 {len(rule['mapping'])} 条"
        if kind == "numeric":
            return (f"数值格式化 字段[{column}] 模式={rule['mode']} "
                    f"小数位数={rule['decimal_places']}")
        if kind == "date":
            return f"日期标准化 字段[{column}] 格式={rule['date_format']}"
        return f"字符串处理 字段[{column}] 模式={rule['mode']}"

    # ------------------------------------------------------------ 1. 数据导入

    def import_menu(self):
        self._submenu("数据导入", [
            ("导入 Excel 文件", self.import_file),
            ("查看工作表信息", self.show_sheets),
            ("选择工作表", self.select_sheet),
            ("批量导入多个工作表", self.batch_import),
            ("查看数据元数据", self.show_metadata),
            ("数据预览", self.preview_data),
        ])

    def import_file(self):
        path = ask_file_path("请输入 Excel 文件路径（.xlsx/.xls）", extensions=(".xlsx", ".xls"))
        info = loader.open_data_file(path)
        self.file_info = info
        self.sheet_names = loader.list_worksheet_names(info.filePath)
        self.sheet_data = {}
        self.current_sheet = None
        self.df = None
        print(f"已导入文件：{info.fileName}（格式：{info.format}），"
              f"共 {info.worksheetCount} 个工作表：{', '.join(self.sheet_names)}")

    def show_sheets(self):
        self._require_file()
        rows = []
        for index, name in enumerate(self.sheet_names, 1):
            info = loader.get_worksheet_info(self.file_info.filePath, name, index)
            rows.append({"序号": info.index, "工作表名": info.name,
                         "行数": info.rowCount, "列数": info.columnCount})
        print(pd.DataFrame(rows).to_string(index=False))

    def select_sheet(self):
        self._require_file()
        name = ask_option("请选择工作表", [(n, n) for n in self.sheet_names])
        self._activate_sheet(name)

    def batch_import(self):
        self._require_file()
        names = ask_multi_option("请选择要批量导入的工作表", [(n, n) for n in self.sheet_names])
        for name in names:
            if name not in self.sheet_data:
                self.sheet_data[name] = loader.read_worksheet(self.file_info.filePath, name)
        print(f"已导入工作表：{', '.join(names)}")
        current = ask_option("请选择当前工作的工作表", [(n, n) for n in names])
        self._activate_sheet(current)

    def show_metadata(self):
        df = self._require_df()
        meta = loader.field_metadata(df)
        table = pd.DataFrame([{
            "字段名": m.name,
            "数据类型": TYPE_LABELS.get(m.dataType, m.dataType),
            "缺失率": f"{m.missingRate:.2%}",
        } for m in meta])
        print(table.to_string(index=False))

    def preview_data(self):
        df = self._require_df()
        rows = ask_int("请输入预览行数", default=self.preview_rows, min_value=1, max_value=1000)
        self.preview_rows = rows
        print(loader.preview(df, rows).to_string())
        print(f"（共 {len(df)} 行、{len(df.columns)} 列）")

    # ------------------------------------------------------------ 2. 数据格式操作

    def format_menu(self):
        self._submenu("数据格式操作", [
            ("行转列（聚合）", self.row_to_column),
            ("列转行（逐行拆分）", self.column_to_row),
            ("枚举值替换", self.enum_replace),
            ("数值格式化", self.numeric_format),
            ("日期标准化", self.date_format),
            ("字符串处理", self.string_process),
            ("查看 / 清空已保存的格式规则", self.show_formatting_rules),
        ])

    def row_to_column(self):
        df = self._require_df()
        key = ask_column(df, "请选择聚合键字段（相同键的记录合并为一行）")
        value = ask_column(df, "请选择需要合并的值字段")
        if key == value:
            raise ValueError("聚合键字段与值字段不能相同")
        connector = ask_raw_text("请输入中间连接符（直接回车默认 ', '，输入 none 表示无连接符）", ", ")
        if connector.lower() == "none":
            connector = ""
        prefix = ask_raw_text("请输入前缀文本（直接回车表示无）")
        suffix = ask_raw_text("请输入后缀文本（直接回车表示无）")
        result = dp.row_to_column(df, key, value, connector, prefix, suffix)
        self._review_and_commit(result, f"行转列({key}->{value})")

    def column_to_row(self):
        df = self._require_df()
        column = ask_column(df, "请选择需要按分隔符拆分的字段")
        delimiter = ask_option("请选择分隔符", DELIMITER_OPTIONS)
        prefix = ask_raw_text("请输入前缀文本（直接回车表示无）")
        suffix = ask_raw_text("请输入后缀文本（直接回车表示无）")
        quote = ask_option("请选择文本标记方式", QUOTE_OPTIONS)
        result = dp.column_to_row(df, column, delimiter, prefix, suffix, quote)
        self._review_and_commit(result, f"列转行({column})")

    def enum_replace(self):
        df = self._require_df()
        column = ask_column(df, "请选择需要替换的枚举字段")
        path = ask_file_path("请输入映射表文件路径（csv/xlsx，首行为表头，第一列原值、第二列新值）",
                             extensions=(".csv", ".xlsx", ".xls"))
        mapping = dp.load_mapping_table(path)
        print(f"已加载映射规则 {len(mapping)} 条。")
        self._apply_formatting({"type": "enum", "column": column, "mapping": mapping},
                               f"枚举替换({column})")

    def numeric_format(self):
        df = self._require_df()
        column = _ask_numeric_column(df, "请选择需要格式化的数值字段")
        mode = ask_option("请选择数值格式", NUMERIC_FORMAT_OPTIONS)
        places = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
        self._apply_formatting({"type": "numeric", "column": column,
                                "decimal_places": places, "mode": mode},
                               f"数值格式化({column})")

    def date_format(self):
        df = self._require_df()
        column = ask_column(df, "请选择日期字段")
        choice = ask_option("请选择日期格式", [("ISO", "ISO 8601 标准（YYYY-MM-DD）"),
                                             ("custom", "自定义格式")])
        if choice == "ISO":
            fmt = "ISO"
        else:
            fmt = ask_text("请输入自定义日期格式（如 %Y/%m/%d、%Y年%m月%d日）")
        self._apply_formatting({"type": "date", "column": column, "date_format": fmt},
                               f"日期标准化({column})")

    def string_process(self):
        df = self._require_df()
        column = ask_column(df, "请选择需要处理的字符串字段")
        mode = ask_option("请选择字符串处理方式", STRING_OPTIONS)
        self._apply_formatting({"type": "string", "column": column, "mode": mode},
                               f"字符串处理({column})")

    def show_formatting_rules(self):
        if not self.formatting_rules:
            print("当前没有已保存的格式规则。")
            return
        for index, rule in enumerate(self.formatting_rules, 1):
            print(f"  {index}. {self._describe_rule(rule)}")
        if ask_yes_no("是否清空所有格式规则", default=False):
            self.formatting_rules.clear()
            print("已清空格式规则。")

    # ------------------------------------------------------------ 3. 数据内容清洗

    def clean_menu(self):
        self._submenu("数据内容清洗", [
            ("缺失值统计", self.missing_statistics),
            ("缺失值处理", self.missing_handling),
            ("异常值检测（IQR）", self.outlier_detection),
            ("异常值处理", self.outlier_handling),
            ("Z-score 标准化", self.zscore_normalization),
        ])

    def missing_statistics(self):
        df = self._require_df()
        print(dp.missing_stats_by_field(df).to_string(index=False))
        for key, value in dp.missing_stats_by_record(df).items():
            if isinstance(value, float):
                print(f"{key}：{value:.2%}")
            else:
                print(f"{key}：{value}")

    def missing_handling(self):
        df = self._require_df()
        column = ask_column(df, "请选择需要处理缺失值的字段")
        method = ask_option("请选择缺失值处理方式", MISSING_OPTIONS)
        if method == "constant":
            value = ask_raw_text("请输入用于填充的常量")
            result = dp.fill_missing_constant(df, column, value)
        else:
            result = dp.handle_missing_values_fill(df, column, method)
        print(f"字段 '{column}' 缺失数：处理前 {int(df[column].isna().sum())}，"
              f"处理后 {int(result[column].isna().sum())}")
        self._review_and_commit(result, f"缺失值处理({column}, {method})")

    def outlier_detection(self):
        df = self._require_df()
        column = _ask_numeric_column(df, "请选择需要检测异常值的数值字段")
        lower, upper, q1, q3 = analysis.iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
        total = max(len(df), 1)
        print(f"Q1={q1:.4f}  Q3={q3:.4f}  下界={lower:.4f}  上界={upper:.4f}")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / total:.2%}）")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string())
        self.history.add(f"异常值检测({column})",
                         f"异常值 {len(outliers)} 条", outliers)

    def outlier_handling(self):
        df = self._require_df()
        column = _ask_numeric_column(df, "请选择需要处理异常值的数值字段")
        handling = ask_option("请选择异常值处理方式", OUTLIER_HANDLING_OPTIONS)
        result = dp.handle_outliers(df, column, handling)
        self._review_and_commit(result, f"异常值处理({column}, {handling})")

    def zscore_normalization(self):
        df = self._require_df()
        column = _ask_numeric_column(df, "请选择需要 Z-score 标准化的数值字段")
        threshold = ask_float("请输入 Z-score 异常阈值", default=3.0, min_value=0.0)
        result = dp.zscore_normalize(df, column, threshold)
        count = int(result[f"{column}_zscore_outlier"].sum())
        print(f"新增列：{column}_zscore、{column}_zscore_outlier；"
              f"超过阈值 {threshold} 的记录数：{count}")
        self._review_and_commit(result, f"Z-score标准化({column})")

    # ------------------------------------------------------------ 4. 统计分析

    def stats_menu(self):
        self._submenu("统计分析", [
            ("描述性统计", self.descriptive_statistics),
            ("频数分布", self.frequency_distribution),
            ("相关系数矩阵", self.correlation),
        ])

    def descriptive_statistics(self):
        df = self._require_df()
        column = ask_column(df, "请选择需要统计的字段")
        stats = analysis.get_descriptive_stats(df, column)
        if "quartiles" in stats:
            q = stats["quartiles"]
            rows = [("均值", stats["mean"]), ("中位数", stats["median"]),
                    ("标准差（样本）", stats["std"]), ("极差", stats["range"]),
                    ("25%分位数（Q1）", q["25%"]), ("75%分位数（Q3）", q["75%"])]
            for label, value in rows:
                print(f"{label}：{value:.4f}")
            result = pd.DataFrame(rows, columns=["指标", "数值"])
        else:
            print(f"唯一值数量：{stats['unique_count']}")
            print(f"众数：{', '.join(stats['mode'])}")
            table = pd.DataFrame({"频数": stats["counts"]})
            table["频率"] = pd.Series(stats["frequencies"])
            table.index.name = "值"
            print(table.to_string())
            result = table.reset_index()
        self.history.add(f"描述性统计({column})", f"字段 {column} 统计完成", result)

    def frequency_distribution(self):
        df = self._require_df()
        column = _ask_numeric_column(df, "请选择数值字段")
        method = ask_option("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")])
        bins = ask_int("请输入分箱数量", default=10, min_value=1, max_value=1000)
        table = analysis.frequency_distribution(df, column, method, bins)
        print(table.to_string(index=False))
        self.history.add(f"频数分布({column})",
                         f"{column} {method} 分箱 {bins} 个", table)

    def correlation(self):
        df = self._require_df()
        numeric = analysis.numeric_columns(df)
        if len(numeric) < 2:
            raise ValueError("数值字段不足两个，无法计算相关系数")
        columns = ask_multi_option("请选择参与计算的数值字段（至少两个）",
                                   [(c, str(c)) for c in numeric])
        if len(columns) < 2:
            raise ValueError("至少需要选择两个数值字段")
        method = ask_option("请选择相关系数方法", [("pearson", "Pearson 相关系数"),
                                                  ("spearman", "Spearman 秩相关系数")])
        matrix = analysis.correlation_matrix(df, columns, method)
        print(matrix.round(4).to_string())
        self.history.add(f"相关系数({method})", f"{len(columns)} 个字段", matrix.reset_index())

    # ------------------------------------------------------------ 5. 数据拆分与导出

    def export_menu(self):
        self._submenu("数据拆分与导出", [
            ("按字段拆分并导出 Excel", self.split_export_excel),
            ("按字段拆分并批量导出 CSV", self.split_export_csv),
            ("导出当前数据", self.export_current),
        ])

    def _report_exports(self, paths, groups, operation):
        for path in paths:
            print(f"已生成：{path}")
        summary = pd.DataFrame([{"类别": k, "记录数": len(g)} for k, g in groups.items()])
        self.history.add(operation, f"生成 {len(paths)} 个文件", summary)

    def split_export_excel(self):
        df = self._require_df()
        field = ask_column(df, "请选择拆分字段（分类字段）")
        export_df = self._prepare_export_frame(df)
        groups = splitter.split_by_category(export_df, field)
        out_dir = ask_text("请输入导出目录", default=DEFAULT_OUTPUT_DIR)
        base = ask_text("请输入文件名前缀", default=self._export_base_name())
        paths = splitter.export_split_excel(groups, out_dir, base)
        self._report_exports(paths, groups, f"拆分导出Excel({field})")

    def split_export_csv(self):
        df = self._require_df()
        field = ask_column(df, "请选择拆分字段（分类字段）")
        export_df = self._prepare_export_frame(df)
        groups = splitter.split_by_category(export_df, field)
        sep = ask_option("请选择 CSV 分隔符", [(",", "逗号 ,"), (";", "分号 ;"),
                                              ("\t", "制表符 Tab")])
        out_dir = ask_text("请输入导出目录", default=DEFAULT_OUTPUT_DIR)
        base = ask_text("请输入文件名前缀", default=self._export_base_name())
        paths = splitter.export_split_csv(groups, out_dir, base, sep=sep)
        self._report_exports(paths, groups, f"拆分导出CSV({field})")

    def export_current(self):
        df = self._require_df()
        fmt = ask_option("请选择导出格式", [("xlsx", "Excel (.xlsx)"), ("csv", "CSV (.csv)")])
        export_df = self._prepare_export_frame(df)
        default_path = os.path.join(DEFAULT_OUTPUT_DIR, f"{self._export_base_name()}.{fmt}")
        path = ask_text("请输入导出文件路径", default=default_path)
        saved = splitter.export_dataframe(export_df, path, fmt)
        print(f"已导出：{os.path.abspath(saved)}")
        self.history.add("导出当前数据", f"导出为 {fmt}", export_df)

    # ------------------------------------------------------------ 操作历史

    def history_menu(self):
        self._submenu("操作历史", [
            ("查看历史记录", self.show_history),
            ("查看某条历史结果数据", self.show_history_result),
            ("将历史结果载入为当前数据", self.load_history_result),
            ("保存历史记录到文件", self.save_history),
            ("从文件加载历史记录", self.load_history),
        ])

    def show_history(self):
        entries = self.history.entries()
        if not entries:
            print("暂无历史记录。")
            return
        for index, entry in enumerate(entries, 1):
            saved = "（含结果文件）" if entry.dataPath else ""
            print(f"  {index}. [{entry.timestamp:%Y-%m-%d %H:%M:%S}] "
                  f"{entry.operationType} - {entry.resultSnapshot} {saved}")

    def _ask_history_index(self):
        entries = self.history.entries()
        if not entries:
            raise ValueError("暂无历史记录")
        return ask_int("请输入历史记录编号", min_value=1, max_value=len(entries)) - 1

    def show_history_result(self):
        index = self._ask_history_index()
        df = self.history.load_result(index)
        print(df.head(self.preview_rows).to_string())
        print(f"（共 {len(df)} 行、{len(df.columns)} 列）")

    def load_history_result(self):
        index = self._ask_history_index()
        df = self.history.load_result(index)
        self.df = df
        self.current_sheet = f"历史结果{index + 1}"
        print(f"已将历史结果载入为当前数据：{len(df)} 行 × {len(df.columns)} 列")

    def save_history(self):
        path = ask_text("请输入保存路径", default=DEFAULT_HISTORY_FILE)
        self.history.save(path)
        print(f"历史记录已保存到：{os.path.abspath(path)}")

    def load_history(self):
        path = ask_file_path("请输入历史记录文件路径（.json）", extensions=(".json",))
        count = self.history.load(path)
        print(f"已加载 {count} 条历史记录。")
