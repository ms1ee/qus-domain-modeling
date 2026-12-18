"""交互式命令行界面模块。"""

import math

import pandas as pd

from . import analysis, data_formatter, data_loader, data_processor, data_transform, exporter
from .data_loader import NUMERICAL, TYPE_LABELS, infer_column_type, to_numeric_series
from .state import SessionState

MAIN_OPTIONS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "历史记录"),
]
MODULE_KEYS = [key for key, _ in MAIN_OPTIONS]

DELIMITERS = [
    ("1", "逗号 ,", ","),
    ("2", "分号 ;", ";"),
    ("3", "空格", " "),
    ("4", "竖线 |", "|"),
    ("5", "自定义", None),
]
TEXT_MARKS = [("1", "不加标记", "none"), ("2", "单引号 '", "single"), ("3", '双引号 "', "double")]
FILL_METHODS = [("1", "均值填充", "mean"), ("2", "中位数填充", "median"),
                ("3", "众数填充", "mode"), ("4", "自定义值填充", "custom")]
OUTLIER_METHODS = [("1", "IQR 方法", "iqr"), ("2", "Z-score 方法", "zscore")]
OUTLIER_ACTIONS = [("1", "标记异常值（新增标记列）", "mark"), ("2", "替换异常值", "replace")]
NUMERIC_MODES = [("1", "保留小数位数", "decimal"), ("2", "百分比", "percent"),
                 ("3", "科学计数法", "scientific")]
DATE_MODES = [("1", "YYYY-MM-DD（ISO 8601 日期）", "date"),
              ("2", "YYYY-MM-DDTHH:MM:SS（ISO 8601 日期时间）", "datetime")]
STRING_MODES = [
    ("1", "转为大写", "upper"),
    ("2", "转为小写", "lower"),
    ("3", "首字母大写", "title"),
    ("4", "去除首尾空格", "trim"),
    ("5", "去除所有空格", "remove_spaces"),
    ("6", "过滤特殊字符", "filter_special"),
]
BINNING_METHODS = [("1", "等宽分箱", "width"), ("2", "等频分箱", "frequency")]
CORR_METHODS = [("1", "Pearson 相关系数", "pearson"), ("2", "Spearman 秩相关系数", "spearman")]


class Navigate(Exception):
    """在任意输入处触发的导航信号（m=主菜单，q=退出，jN=直接跳转）。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class Cli:
    def __init__(self, state=None):
        self.state = state or SessionState()
        self.preview_rows = 10
        self.handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ================= 基础输入 =================
    def ask(self, prompt):
        raw = input(prompt).strip()
        lowered = raw.lower()
        if lowered == "q":
            raise Navigate("q")
        if lowered == "m":
            raise Navigate(None)
        if lowered.startswith("j") and lowered[1:] in MODULE_KEYS:
            raise Navigate(lowered[1:])
        return raw

    def ask_text(self, prompt, default=""):
        raw = self.ask(prompt)
        return raw if raw else default

    def ask_choice(self, prompt, valid_keys):
        while True:
            raw = self.ask(prompt)
            if raw in valid_keys:
                return raw
            print(f"输入无效，请从 {' / '.join(valid_keys)} 中选择。")

    def choose(self, title, options):
        print(f"\n{title}")
        for key, label in options:
            print(f"  {key}. {label}")
        return self.ask_choice("请输入编号：", [key for key, _ in options])

    def pick(self, title, table):
        key = self.choose(title, [(k, label) for k, label, _ in table])
        for k, _, value in table:
            if k == key:
                return value
        raise ValueError("选项无效")

    def ask_int(self, prompt, default=None, minimum=None, maximum=None):
        while True:
            raw = self.ask(prompt)
            if not raw and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print("输入无效，请输入整数。")
                continue
            if minimum is not None and value < minimum:
                print(f"请输入不小于 {minimum} 的整数。")
                continue
            if maximum is not None and value > maximum:
                print(f"请输入不大于 {maximum} 的整数。")
                continue
            return value

    def ask_float(self, prompt, default=None, minimum=None):
        while True:
            raw = self.ask(prompt)
            if not raw and default is not None:
                return default
            try:
                value = float(raw)
            except ValueError:
                print("输入无效，请输入数值。")
                continue
            if not math.isfinite(value):
                print("请输入有限的数值。")
                continue
            if minimum is not None and value < minimum:
                print(f"请输入不小于 {minimum} 的数值。")
                continue
            return value

    def ask_yes_no(self, prompt, default=False):
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            raw = self.ask(f"{prompt} {hint}：").lower()
            if not raw:
                return default
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def ask_index(self, count, prompt):
        return self.ask_int(prompt, minimum=1, maximum=count) - 1

    def ask_index_list(self, count, prompt):
        while True:
            raw = self.ask(prompt)
            parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
            indexes = []
            valid = bool(parts)
            for part in parts:
                if not part.isdigit() or not 1 <= int(part) <= count:
                    valid = False
                    break
                if int(part) - 1 not in indexes:
                    indexes.append(int(part) - 1)
            if valid and indexes:
                return indexes
            print("编号输入无效，请重新输入。")

    def ask_delimiter(self):
        key = self.choose("请选择分隔符：", [(k, label) for k, label, _ in DELIMITERS])
        for k, _, value in DELIMITERS:
            if k == key and value is not None:
                return value
        return self.ask_text("请输入自定义分隔符（不能为空）：", ",") or ","

    def ask_encoding(self, default="utf-8-sig"):
        while True:
            raw = self.ask_text(f"请输入文件编码（默认 {default}）：", default)
            try:
                return exporter.validate_encoding(raw)
            except ValueError:
                print("不支持的编码，请重新输入。")

    # ================= 字段选择 =================
    def _fields(self, df, numeric=False):
        fields = [c for c in df.columns if not numeric or infer_column_type(df[c]) == NUMERICAL]
        if not fields:
            raise ValueError("没有符合条件的字段")
        return fields

    def _show_fields(self, fields, df):
        print("可选字段：")
        for i, column in enumerate(fields, 1):
            print(f"  {i}. {column}（{TYPE_LABELS[infer_column_type(df[column])]}）")

    def ask_column(self, df, prompt, numeric=False):
        fields = self._fields(df, numeric)
        self._show_fields(fields, df)
        lookup = {str(c): c for c in fields}
        while True:
            raw = self.ask(prompt)
            if raw in lookup:
                return lookup[raw]
            if raw.isdigit() and 1 <= int(raw) <= len(fields):
                return fields[int(raw) - 1]
            print("字段输入无效，请输入编号或字段名。")

    def ask_columns(self, df, prompt, numeric=False, allow_empty=False):
        fields = self._fields(df, numeric)
        self._show_fields(fields, df)
        lookup = {str(c): c for c in fields}
        while True:
            raw = self.ask(prompt)
            if not raw:
                if allow_empty:
                    return None
                print("请至少选择一个字段。")
                continue
            selected = []
            valid = True
            for part in [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]:
                if part in lookup:
                    column = lookup[part]
                elif part.isdigit() and 1 <= int(part) <= len(fields):
                    column = fields[int(part) - 1]
                else:
                    valid = False
                    break
                if column not in selected:
                    selected.append(column)
            if valid and selected:
                return selected
            print("字段输入无效，请重新输入。")

    # ================= 通用辅助 =================
    def require_data(self):
        df = self.state.current_df
        if df is None:
            print("尚未导入数据，请先执行【数据导入】。")
        return df

    def print_status(self):
        df = self.state.current_df
        if df is None:
            print("\n当前状态：未导入数据")
        else:
            source = f"，来源：{self.state.source_file}" if self.state.source_file else ""
            print(f"\n当前数据集：{self.state.active_name}（{df.shape[0]} 行 × {df.shape[1]} 列）{source}")

    def run_action(self, action, *args):
        try:
            return action(*args)
        except (Navigate, EOFError):
            raise
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")
            return None

    def apply_result(self, operation, summary, result_df=None, replace=False):
        """显示结果、按需替换当前数据，并询问是否保存到历史记录。"""
        print(f"\n{summary}")
        if result_df is not None:
            print(result_df.head(self.preview_rows).to_string(index=False))
        if replace and result_df is not None:
            self.state.current_df = result_df
            print("当前数据已更新。")
        save = False
        if result_df is not None:
            save = self.ask_yes_no("是否将本次结果保存到历史记录？")
        self.state.record(operation, summary, result_df if save else None)
        print("已记录到历史记录。")

    def _format_rules_choice(self):
        rules = self.state.format_rules
        if not any(rules.get(key) for key in rules):
            print("提示：尚未配置任何格式规则，导出时将不做格式化。")
            return False, rules
        return self.ask_yes_no("是否应用已配置的格式规则？", default=True), rules

    # ================= 主菜单与运行循环 =================
    def main_menu(self):
        print("\n========== 主菜单 ==========")
        self.print_status()
        print("提示：任意输入处可输入 m 返回主菜单、q 退出、j+编号 直接切换（如 j2）")
        for key, label in MAIN_OPTIONS:
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        choice = self.ask_choice("请选择功能编号：", MODULE_KEYS + ["0"])
        return "q" if choice == "0" else choice

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具。")
        target = None
        while True:
            try:
                if target is None:
                    target = self.main_menu()
                if target == "q":
                    break
                target = self.handlers[target]()
            except Navigate as nav:
                target = nav.target
                if target == "q":
                    break
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception as exc:
                print(f"操作失败：{exc}")
                target = None
        print("感谢使用，再见！")

    # ================= 1. 数据导入 =================
    def menu_import(self):
        while True:
            self.print_status()
            choice = self.choose("【数据导入】", [
                ("1", "导入 Excel 文件"),
                ("2", "查看数据元数据"),
                ("3", "数据预览"),
                ("4", "切换当前数据集"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return None
            actions = {"1": self.import_file, "2": self.show_metadata,
                       "3": self.preview_data, "4": self.switch_dataset}
            self.run_action(actions[choice])

    def ask_path(self):
        while True:
            raw = self.ask("请输入 Excel 文件路径（.xlsx/.xls）：").strip().strip('"').strip("'")
            try:
                return data_loader.validate_file(raw)
            except (FileNotFoundError, ValueError) as exc:
                print(f"输入有误：{exc}")

    def import_file(self):
        path = self.ask_path()
        sheets = data_loader.list_sheets(path)
        print(f"\n该文件包含 {len(sheets)} 个工作表：")
        for i, name in enumerate(sheets, 1):
            print(f"  {i}. {name}")
        mode = self.choose("导入方式：", [
            ("1", "导入单个工作表"),
            ("2", "导入多个工作表"),
            ("3", "批量导入全部工作表"),
            ("0", "取消"),
        ])
        if mode == "0":
            return
        if mode == "1":
            names = [sheets[self.ask_index(len(sheets), "请输入工作表编号：")]]
        elif mode == "2":
            names = [sheets[i] for i in self.ask_index_list(len(sheets), "请输入多个工作表编号（逗号分隔）：")]
        else:
            names = list(sheets)

        datasets = data_loader.read_sheets(path, names)
        self.state.load_datasets(path, datasets)
        print("\n导入完成：")
        for name, df in datasets.items():
            print(f"  {name}：{df.shape[0]} 行 × {df.shape[1]} 列")
        if len(names) > 1:
            self.state.set_active(names[self.ask_index(len(names), "请选择当前工作的数据集编号：")])
        print(f"当前数据集：{self.state.active_name}")

    def show_metadata(self):
        df = self.require_data()
        if df is None:
            return
        print("\n数据元数据：")
        print(data_loader.get_metadata(df).to_string(index=False))
        stats = data_processor.missing_statistics(df)
        print(f"\n记录维度缺失统计：总记录数 {stats['total_records']}，"
              f"含缺失记录 {stats['records_with_missing']}，"
              f"缺失记录占比 {stats['missing_record_ratio']:.2%}")

    def preview_data(self):
        df = self.require_data()
        if df is None:
            return
        self.preview_rows = self.ask_int(f"请输入预览行数（默认 {self.preview_rows}）：",
                                         default=self.preview_rows, minimum=1)
        print(data_loader.preview_data(df, self.preview_rows).to_string())

    def switch_dataset(self):
        names = list(self.state.datasets)
        if len(names) <= 1:
            print("当前只有一个数据集。")
            return
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        self.state.set_active(names[self.ask_index(len(names), "请选择数据集编号：")])
        print(f"已切换到：{self.state.active_name}")

    # ================= 2. 数据格式操作 =================
    def menu_format(self):
        while True:
            self.print_status()
            choice = self.choose("【数据格式操作】", [
                ("1", "行列转换"),
                ("2", "枚举值替换"),
                ("3", "数值格式化"),
                ("4", "日期标准化（ISO 8601）"),
                ("5", "字符串处理"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return None
            actions = {"1": self.transform_menu, "2": self.enum_replace,
                       "3": self.numeric_format, "4": self.date_format,
                       "5": self.string_process}
            self.run_action(actions[choice])

    def transform_menu(self):
        choice = self.choose("【行列转换】", [
            ("1", "行转列（按关键字段聚合值）"),
            ("2", "列转行（逐行合并，逗号分隔）"),
            ("0", "返回"),
        ])
        if choice == "1":
            self.run_action(self.rows_to_columns_action)
        elif choice == "2":
            self.run_action(self.columns_to_rows_action)

    def rows_to_columns_action(self):
        df = self.require_data()
        if df is None:
            return
        key = self.ask_column(df, "请选择聚合关键字段（编号或字段名）：")
        value = self.ask_column(df, "请选择需要合并的值字段（编号或字段名）：")
        delimiter = self.ask_delimiter()
        connector = self.ask_text("请输入中间连接符（无则直接回车）：", "")
        prefix = self.ask_text("请输入前缀文本（无则直接回车）：", "")
        suffix = self.ask_text("请输入后缀文本（无则直接回车）：", "")
        result = data_transform.rows_to_columns(df, key, value, delimiter, connector, prefix, suffix)
        summary = f"行转列：按 {key} 聚合 {value}，分隔符 '{delimiter}'，共 {len(result)} 组"
        self.apply_result("行转列", summary, result, replace=True)

    def columns_to_rows_action(self):
        df = self.require_data()
        if df is None:
            return
        columns = self.ask_columns(df, "请选择需要合并的字段（编号或字段名，逗号分隔）：")
        text_mark = self.pick("文本标记方式：", TEXT_MARKS)
        connector = self.ask_text("请输入中间连接符（无则直接回车）：", "")
        prefix = self.ask_text("请输入前缀文本（无则直接回车）：", "")
        suffix = self.ask_text("请输入后缀文本（无则直接回车）：", "")
        result = data_transform.columns_to_rows(df, columns, text_mark, connector, prefix, suffix)
        summary = f"列转行：合并字段 {', '.join(map(str, columns))}，共 {len(result)} 行"
        self.apply_result("列转行", summary, result, replace=True)

    def enum_replace(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要替换的枚举字段（编号或字段名）：")
        print("请输入映射规则，格式：原值=新值，多组用英文逗号分隔，例如：男=M,女=F")
        mapping = data_formatter.parse_mapping(self.ask("映射规则：") )
        result = data_formatter.replace_enum_values(df, column, mapping)
        self.state.format_rules["enum"][column] = mapping
        self.apply_result("枚举值替换", f"字段 {column} 已替换 {len(mapping)} 组映射", result, replace=True)

    def numeric_format(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要格式化的数值字段：", numeric=True)
        decimals = self.ask_int("请输入保留小数位数（默认 2）：", default=2, minimum=0, maximum=15)
        mode = self.pick("数值格式类型：", NUMERIC_MODES)
        result = data_formatter.format_numeric(df, column, decimals, mode)
        self.state.format_rules["numeric"][column] = {"decimals": decimals, "mode": mode}
        self.apply_result("数值格式化", f"字段 {column}：{mode} 格式，{decimals} 位小数", result, replace=True)

    def date_format(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要标准化的日期字段：")
        fmt = self.pick("目标日期格式（ISO 8601）：", DATE_MODES)
        result = data_formatter.format_date(df, column, fmt)
        self.state.format_rules["date"][column] = fmt
        self.apply_result("日期标准化", f"字段 {column} 已转换为 ISO 8601（{fmt}）", result, replace=True)

    def string_process(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要处理的字符串字段：")
        mode = self.pick("字符串处理方式：", STRING_MODES)
        result = data_formatter.process_strings(df, column, mode)
        self.state.format_rules["string"][column] = mode
        self.apply_result("字符串处理", f"字段 {column} 已按 {mode} 处理", result, replace=True)

    # ================= 3. 数据内容清洗 =================
    def menu_clean(self):
        while True:
            self.print_status()
            choice = self.choose("【数据内容清洗】", [
                ("1", "缺失值统计（按记录）"),
                ("2", "删除缺失记录"),
                ("3", "数值字段缺失值填充"),
                ("4", "IQR 异常值检测"),
                ("5", "异常值处理（标记/替换）"),
                ("6", "Z-score 标准化转换"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return None
            actions = {"1": self.missing_stats, "2": self.delete_missing,
                       "3": self.fill_missing, "4": self.detect_outliers,
                       "5": self.handle_outliers, "6": self.zscore_convert}
            self.run_action(actions[choice])

    def missing_stats(self):
        df = self.require_data()
        if df is None:
            return
        stats = data_processor.missing_statistics(df)
        print("\n缺失值统计（按记录维度）：")
        print(f"  总记录数：{stats['total_records']}")
        print(f"  含缺失值记录数：{stats['records_with_missing']}")
        print(f"  缺失记录占比：{stats['missing_record_ratio']:.2%}")
        print(f"  完整记录数：{stats['complete_records']}")

    def delete_missing(self):
        df = self.require_data()
        if df is None:
            return
        columns = self.ask_columns(df, "请输入判断缺失的字段（逗号分隔，直接回车表示全部字段）：",
                                   allow_empty=True)
        result = data_processor.delete_missing_records(df, columns)
        removed = len(df) - len(result)
        self.apply_result("删除缺失记录", f"删除 {removed} 条含缺失值的记录，剩余 {len(result)} 条",
                          result, replace=True)

    def fill_missing(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要填充的数值字段：", numeric=True)
        method = self.pick("填充方式：", FILL_METHODS)
        if method == "custom":
            value = self.ask_float("请输入自定义填充值：")
            method = f"custom={value}"
        missing_before = int(df[column].isna().sum())
        result = data_processor.handle_missing_values_fill(df, column, method)
        self.apply_result("缺失值填充", f"字段 {column} 使用 {method} 填充 {missing_before} 个缺失值",
                          result, replace=True)

    def detect_outliers(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要检测的数值字段：", numeric=True)
        outliers = analysis.detect_outliers_iqr(df, column)
        lower, upper = analysis.iqr_bounds(to_numeric_series(df[column]))
        summary = (f"字段 {column} 的 IQR 异常值 {len(outliers)} 条"
                   f"（正常范围 [{lower:.4f}, {upper:.4f}]）")
        self.apply_result("IQR异常值检测", summary, outliers, replace=False)

    def handle_outliers(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要处理的数值字段：", numeric=True)
        method = self.pick("异常值检测方法：", OUTLIER_METHODS)
        threshold = 3.0
        if method == "zscore":
            threshold = self.ask_float("请输入 Z-score 阈值（默认 3.0）：", default=3.0, minimum=0.0)
        action = self.pick("处理方式：", OUTLIER_ACTIONS)
        result = data_processor.handle_outliers(df, column, method, action, threshold)
        if action == "mark":
            count = int(result[f"{column}_outlier"].sum())
            summary = f"字段 {column} 使用 {method} 标记异常值 {count} 条（新增列 {column}_outlier）"
        else:
            summary = f"字段 {column} 使用 {method} 替换异常值完成"
        self.apply_result("异常值处理", summary, result, replace=True)

    def zscore_convert(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择需要标准化的数值字段：", numeric=True)
        threshold = self.ask_float("请输入 Z-score 异常阈值（默认 3.0）：", default=3.0, minimum=0.0)
        result = data_processor.add_zscore_column(df, column)
        flagged = int((result[f"{column}_zscore"].abs() > threshold).sum())
        summary = (f"已生成标准化列 {column}_zscore；|Z| > {threshold} 的记录 {flagged} 条")
        self.apply_result("Z-score标准化", summary, result, replace=True)

    # ================= 4. 统计分析 =================
    def menu_stats(self):
        while True:
            self.print_status()
            choice = self.choose("【统计分析】", [
                ("1", "描述性统计"),
                ("2", "数值字段频数分布"),
                ("3", "字段相关系数"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return None
            actions = {"1": self.descriptive_stats, "2": self.frequency_distribution,
                       "3": self.correlation}
            self.run_action(actions[choice])

    @staticmethod
    def _stats_row(column, kind, stats):
        row = {"字段": str(column), "类型": kind}
        if kind == analysis.NUMERICAL_FIELD:
            row.update({
                "均值": stats["mean"], "中位数": stats["median"], "标准差": stats["std"],
                "极差": stats["range"], "25%分位数": stats["quartiles"]["25%"],
                "75%分位数": stats["quartiles"]["75%"],
            })
        elif kind == analysis.CATEGORICAL_FIELD:
            row.update({"众数": stats["mode"], "唯一值数": stats["unique_count"]})
        else:
            row.update({"唯一值数": stats["unique_count"], "众数": stats["mode"]})
        return row

    def descriptive_stats(self):
        df = self.require_data()
        if df is None:
            return
        scope = self.choose("统计范围：", [("1", "单个字段"), ("2", "全部字段")])
        columns = [self.ask_column(df, "请选择字段（编号或字段名）：")] if scope == "1" else list(df.columns)
        rows = []
        for column in columns:
            kind = analysis.classify_field(df[column])
            stats = analysis.get_descriptive_stats(df, column)
            print(f"\n字段：{column}（{kind}）")
            if kind == analysis.NUMERICAL_FIELD:
                print(f"  均值：{stats['mean']:.4f}  中位数：{stats['median']:.4f}  标准差：{stats['std']:.4f}")
                print(f"  极差：{stats['range']:.4f}  25%分位数：{stats['quartiles']['25%']:.4f}  "
                      f"75%分位数：{stats['quartiles']['75%']:.4f}")
            elif kind == analysis.CATEGORICAL_FIELD:
                print(f"  唯一值数：{stats['unique_count']}  众数：{stats['mode']}")
                for value, count in stats["counts"].items():
                    print(f"    {value}：频数 {count}，频率 {stats['frequencies'][value]:.2%}")
            else:
                print(f"  唯一值数：{stats['unique_count']}  众数：{stats['mode']}")
            rows.append(self._stats_row(column, kind, stats))
        table = pd.DataFrame(rows)
        self.apply_result("描述性统计", f"完成 {len(columns)} 个字段的描述性统计", table, replace=False)

    def frequency_distribution(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择数值字段：", numeric=True)
        bins = self.ask_int("请输入分组数（默认 10）：", default=10, minimum=1, maximum=200)
        method = self.pick("分箱方式：", BINNING_METHODS)
        table = analysis.frequency_distribution(df, column, bins, method)
        print(table.to_string(index=False))
        self.apply_result("频数分布", f"字段 {column} 频数分布（{method} 分箱，{len(table)} 组）",
                          table, replace=False)

    def correlation(self):
        df = self.require_data()
        if df is None:
            return
        columns = self.ask_columns(df, "请选择参与分析的数值字段（至少两个，逗号分隔）：", numeric=True)
        if len(columns) < 2:
            raise ValueError("至少需要两个数值字段")
        method = self.pick("相关系数方法：", CORR_METHODS)
        matrix = analysis.correlation_matrix(df, columns, method).round(4)
        print(matrix.to_string())
        table = matrix.reset_index().rename(columns={"index": "字段"})
        self.apply_result("相关系数", f"{method} 相关系数矩阵，字段数 {len(columns)}", table, replace=False)

    # ================= 5. 数据拆分与导出 =================
    def menu_export(self):
        while True:
            self.print_status()
            choice = self.choose("【数据拆分与导出】", [
                ("1", "按字段拆分：每个取值输出一个独立 Excel 文件"),
                ("2", "按字段拆分：输出到单个工作簿的多个工作表"),
                ("3", "按字段拆分：批量导出 CSV"),
                ("4", "导出当前数据为 Excel 文件"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return None
            actions = {"1": self.export_split_excel, "2": self.export_split_workbook,
                       "3": self.export_split_csv, "4": self.export_current}
            self.run_action(actions[choice])

    def export_split_excel(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择拆分字段：")
        out_dir = self.ask_text("请输入输出目录（默认 output）：", "output")
        apply_format, rules = self._format_rules_choice()
        paths = exporter.export_split_excel(df, column, out_dir, apply_format, rules)
        summary = f"按 {column} 拆分导出 {len(paths)} 个 Excel 文件至 {out_dir}"
        print(summary)
        for path in paths:
            print(f"  {path}")
        self.state.record("拆分导出Excel", summary)

    def export_split_workbook(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择拆分字段：")
        file_path = self.ask_text("请输入输出文件路径（默认 output/split_workbook.xlsx）：",
                                  "output/split_workbook.xlsx")
        apply_format, rules = self._format_rules_choice()
        exporter.export_split_workbook(df, column, file_path, apply_format, rules)
        summary = f"按 {column} 拆分导出至工作簿 {file_path}"
        print(summary)
        self.state.record("拆分导出工作簿", summary)

    def export_split_csv(self):
        df = self.require_data()
        if df is None:
            return
        column = self.ask_column(df, "请选择拆分字段：")
        delimiter = self.ask_delimiter()
        encoding = self.ask_encoding()
        out_dir = self.ask_text("请输入输出目录（默认 output）：", "output")
        apply_format, rules = self._format_rules_choice()
        paths = exporter.export_split_csv(df, column, out_dir, delimiter, encoding, apply_format, rules)
        summary = f"按 {column} 批量导出 {len(paths)} 个 CSV 文件至 {out_dir}（分隔符 '{delimiter}'，编码 {encoding}）"
        print(summary)
        self.state.record("批量导出CSV", summary)

    def export_current(self):
        df = self.require_data()
        if df is None:
            return
        file_path = self.ask_text("请输入输出文件路径（默认 output/current_data.xlsx）：",
                                  "output/current_data.xlsx")
        apply_format, rules = self._format_rules_choice()
        data = df
        if apply_format and rules:
            data = data_formatter.apply_format_rules(df, rules)
        exporter.export_excel(data, file_path)
        summary = f"当前数据已导出至 {file_path}"
        print(summary)
        self.state.record("导出Excel", summary)

    # ================= 6. 历史记录 =================
    def menu_history(self):
        while True:
            self.print_status()
            choice = self.choose("【历史记录】", [
                ("1", "查看历史记录"),
                ("2", "加载历史结果为当前数据"),
                ("3", "预览历史结果内容"),
                ("4", "保存当前数据到历史记录"),
                ("0", "返回主菜单"),
            ])
            if choice == "0":
                return None
            actions = {"1": self.show_history, "2": self.load_history_result,
                       "3": self.preview_history_result, "4": self.save_current_to_history}
            self.run_action(actions[choice])

    def show_history(self):
        lines = self.state.format_history()
        if not lines:
            print("暂无历史记录。")
            return
        print("\n历史记录：")
        for line in lines:
            print(f"  {line}")

    def _ask_history_index(self):
        if not self.state.history:
            raise ValueError("暂无历史记录")
        return self.ask_int("请输入历史记录编号：", minimum=1)

    def load_history_result(self):
        index = self._ask_history_index()
        df = self.state.load_result(index)
        name = f"历史结果#{index}"
        self.state.datasets[name] = df
        self.state.set_active(name)
        print(f"已加载历史结果 #{index} 为当前数据（{df.shape[0]} 行 × {df.shape[1]} 列）。")

    def preview_history_result(self):
        index = self._ask_history_index()
        df = self.state.load_result(index)
        print(df.head(self.preview_rows).to_string(index=False))

    def save_current_to_history(self):
        df = self.require_data()
        if df is None:
            return
        note = self.ask_text("请输入本次保存的说明（默认：保存当前数据）：", "保存当前数据")
        self.state.record("保存当前数据", note, df)
        print("当前数据已保存到历史记录。")
