"""交互式命令行界面：主菜单、功能子菜单、功能调度与状态管理。"""
import pandas as pd

import analysis
import data_io
import data_processor as dp
import splitter
from data_io import DataIOError
from history import OperationHistory
from validators import (InputCancelled, ask_file, ask_int, ask_optional_int,
                        ask_option, ask_selection, ask_text, ask_yes_no, read_input)

MAIN_MENU = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "历史记录",
    "0": "退出程序",
}

DELIMITER_OPTIONS = {
    "1": ("逗号", ","),
    "2": ("分号", ";"),
    "3": ("竖线", "|"),
    "4": ("空格", " "),
    "5": ("换行", "\n"),
    "6": ("制表符", "\t"),
    "7": ("自定义", None),
}
TEXT_MARK_OPTIONS = {
    "1": ("单引号", "single"),
    "2": ("双引号", "double"),
    "3": ("不加标记", "none"),
}
NUMBER_FORMAT_OPTIONS = {
    "1": ("保持原样", "none"),
    "2": ("百分比", "percent"),
    "3": ("科学计数法", "scientific"),
}
DATE_FORMAT_OPTIONS = {
    "1": ("不处理", None),
    "2": ("%Y-%m-%d", "%Y-%m-%d"),
    "3": ("%Y/%m/%d", "%Y/%m/%d"),
    "4": ("%Y年%m月%d日", "%Y年%m月%d日"),
    "5": ("自定义格式", "custom"),
}
STRING_MODE_OPTIONS = {
    "1": ("不处理", "none"),
    "2": ("转大写", "upper"),
    "3": ("转小写", "lower"),
    "4": ("首字母大写", "title"),
    "5": ("去除空格", "strip_spaces"),
    "6": ("过滤特殊字符", "filter_special"),
}
FILL_OPTIONS = {
    "1": ("均值（仅数值字段）", "mean"),
    "2": ("中位数（仅数值字段）", "median"),
    "3": ("众数", "mode"),
    "4": ("零值", "zero"),
    "5": ("前向填充", "ffill"),
    "6": ("后向填充", "bfill"),
    "7": ("自定义常量", "constant"),
}
OUTLIER_OPTIONS = {
    "1": ("标记异常值（新增标记列）", "mark"),
    "2": ("替换为 IQR 边界值", "clip"),
    "3": ("替换为空值", "nan"),
    "4": ("替换为中位数", "median"),
    "5": ("不处理", "none"),
}
CORRELATION_OPTIONS = {
    "1": ("Pearson 相关系数", "pearson"),
    "2": ("Spearman 相关系数", "spearman"),
}
BINNING_OPTIONS = {
    "1": ("等宽分箱", "equal_width"),
    "2": ("等频分箱", "equal_frequency"),
}
TRANSFORM_MODE_OPTIONS = {
    "1": ("行转列（按聚合键合并多行的值）", "row_to_column"),
    "2": ("按行合并（每行转为一条文本）", "row_by_row"),
}


def pick(prompt, table, show=True):
    """根据 {编号: (说明, 值)} 表进行选择，返回对应的值。"""
    options = {key: label for key, (label, _) in table.items()}
    key = ask_option(prompt, options, show)
    return table[key][1]


def ask_delimiter():
    """选择分隔符，支持自定义。"""
    key = ask_option("请选择分隔符", {k: v[0] for k, v in DELIMITER_OPTIONS.items()})
    value = DELIMITER_OPTIONS[key][1]
    if value is None:
        return ask_text("请输入自定义分隔符")
    return value


def format_descriptive(stats):
    """将描述性统计结果格式化为文本。"""
    lines = []
    if "mean" in stats:
        lines.append(f"均值：{stats['mean']:.4f}")
        lines.append(f"中位数：{stats['median']:.4f}")
        lines.append(f"标准差：{stats['std']:.4f}")
        lines.append(f"极差：{stats['range']:.4f}")
        lines.append(f"25% 分位数（Q1）：{stats['quartiles']['25%']:.4f}")
        lines.append(f"75% 分位数（Q3）：{stats['quartiles']['75%']:.4f}")
    else:
        lines.append(f"唯一值数量：{stats['unique_count']}")
        lines.append(f"众数：{stats['mode']}")
        lines.append("频数与频率：")
        for value, count in list(stats["counts"].items())[:50]:
            ratio = stats["frequencies"][value]
            lines.append(f"  {value}: {count}（{ratio:.2%}）")
        if len(stats["counts"]) > 50:
            lines.append("  ...（仅显示前 50 项）")
    return "\n".join(lines)


class Session:
    """应用状态：当前文件、工作表、当前数据与历史记录。"""

    def __init__(self, output_dir="output", history_dir="history"):
        self.file_path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.output_dir = output_dir
        self.history_dir = history_dir
        self.history = OperationHistory(max_entries=50)
        self.submenus = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_cleaning,
            "4": self.menu_analysis,
            "5": self.menu_split,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------ 基础工具

    def require_data(self):
        if self.df is None:
            raise ValueError("请先在【数据导入】中导入数据")

    def set_df(self, new_df):
        self.df = new_df
        if self.active_sheet is not None:
            self.sheets[self.active_sheet] = new_df

    def record(self, operation_type, content):
        self.history.add(operation_type, content)

    def numeric_columns(self):
        return [c for c in self.df.columns
                if pd.api.types.is_numeric_dtype(self.df[c])
                and not pd.api.types.is_bool_dtype(self.df[c])]

    # ------------------------------------------------------------ 主循环

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具。输入 ! 可随时取消当前操作。")
        pending = None
        while True:
            key = pending if pending is not None else self.show_main_menu()
            pending = None
            if key == "0":
                print("程序已退出。")
                break
            pending = self.submenus[key]()

    def show_main_menu(self):
        print("\n==================== 主菜单 ====================")
        if self.df is not None:
            print(f"当前数据：工作表『{self.active_sheet}』，"
                  f"{self.df.shape[0]} 行 × {self.df.shape[1]} 列")
        else:
            print("当前数据：未导入")
        return ask_option("请选择功能编号", MAIN_MENU, show=True)

    def run_submenu(self, title, operations):
        """运行功能子菜单。返回 None 表示回到主菜单，否则返回要直接切换到的主菜单编号。"""
        table = {key: (label, func) for key, label, func in operations}
        options = {key: label for key, (label, _) in table.items()}
        options["0"] = "返回主菜单"
        while True:
            print(f"\n----------------- {title} -----------------")
            choice = ask_option("请选择操作编号", options, show=True)
            if choice == "0":
                return None
            func = table[choice][1]
            try:
                func()
            except InputCancelled:
                print("已取消当前操作。")
            except (DataIOError, ValueError, KeyError, IndexError, OSError) as exc:
                print(f"操作失败：{exc}")
            next_key = self.navigate()
            if next_key is not None:
                return next_key

    def navigate(self):
        """操作完成后的导航：可直接切换到其他主功能，回车停留在当前菜单。"""
        print("\n提示：输入 1-6 直接切换到对应功能，输入 0 退出程序，直接回车停留在当前菜单。")
        while True:
            text = input("切换功能：").strip()
            if text == "":
                return None
            if text in MAIN_MENU:
                return text
            print("输入无效：请输入 0-6 之间的功能编号，或直接回车。")

    # ------------------------------------------------------------ 1. 数据导入

    def menu_import(self):
        return self.run_submenu("数据导入", [
            ("1", "选择 Excel 文件并导入工作表（支持多选/批量）", self.import_file),
            ("2", "查看数据元数据", self.show_metadata),
            ("3", "数据预览", self.preview_data),
            ("4", "切换当前工作表", self.switch_sheet),
        ])

    def import_file(self):
        path = ask_file("请输入 Excel 文件路径（.xlsx/.xls）",
                        extensions=(".xlsx", ".xls"))
        names = data_io.list_worksheets(path)
        print(f"该文件共包含 {len(names)} 个工作表。")
        selected = ask_selection("请选择要导入的工作表", names,
                                 multiple=True, allow_all=True)
        loaded = data_io.read_worksheets(path, selected)
        self.file_path = path
        self.sheets = loaded
        self.active_sheet = selected[0]
        self.df = loaded[selected[0]]
        for name in selected:
            frame = loaded[name]
            print(f"  工作表『{name}』：{frame.shape[0]} 行 × {frame.shape[1]} 列")
        print(f"当前工作表已切换为『{self.active_sheet}』。")

    def show_metadata(self):
        self.require_data()
        profile = data_io.build_profile(self.df)
        print(f"文件：{self.file_path}")
        print(f"工作表：{self.active_sheet}（{self.df.shape[0]} 行 × {self.df.shape[1]} 列）")
        text = profile.to_string(index=False)
        print(text)
        self.record("数据元数据", text)

    def preview_data(self):
        self.require_data()
        rows = ask_int("请输入预览行数（1-1000）", 1, 1000, default=5)
        print(data_io.preview(self.df, rows).to_string())

    def switch_sheet(self):
        self.require_data()
        names = data_io.list_worksheets(self.file_path)
        target = ask_selection("请选择要切换到的工作表", names)[0]
        if target not in self.sheets:
            self.sheets.update(data_io.read_worksheets(self.file_path, [target]))
        self.sheets[self.active_sheet] = self.df
        self.active_sheet = target
        self.df = self.sheets[target]
        print(f"当前工作表已切换为『{target}』。")

    # ------------------------------------------------------------ 2. 数据格式操作

    def menu_format(self):
        return self.run_submenu("数据格式操作", [
            ("1", "行列转换", self.transform_data),
            ("2", "数据格式化", self.format_data),
        ])

    def transform_data(self):
        self.require_data()
        columns = list(self.df.columns)
        mode = pick("请选择转换模式", TRANSFORM_MODE_OPTIONS)
        config = dp.TransformationConfig()
        config.delimiter = ask_delimiter()
        config.connector = ask_text("请输入连接符（字段名与值之间插入的文本，直接回车表示不加字段名）",
                                    allow_empty=True)
        config.prefix = ask_text("请输入前缀文本（直接回车表示无）", allow_empty=True)
        config.suffix = ask_text("请输入后缀文本（直接回车表示无）", allow_empty=True)
        if mode == "row_to_column":
            key = ask_selection("请选择聚合键字段", columns)[0]
            value_options = [c for c in columns if c != key]
            if not value_options:
                raise ValueError("没有可用的值字段")
            values = ask_selection("请选择值字段（支持多选）", value_options, multiple=True)
            result = dp.row_to_column(self.df, key, values, config)
            title = "行转列结果"
        else:
            config.text_marking_mode = pick("请选择文本标记方式", TEXT_MARK_OPTIONS)
            values = ask_selection("请选择参与合并的字段（支持多选）", columns,
                                   multiple=True, allow_all=True)
            result = dp.column_to_row(self.df, values, config)
            title = "按行合并结果"
        text = result.to_string(index=False)
        print(text if len(result) <= 50 else result.head(50).to_string(index=False) + "\n...（仅显示前 50 行）")
        self.record(title, text)
        if ask_yes_no("是否将结果导出为 Excel 文件", default=False):
            path = ask_text("请输入导出文件路径（如 output/transform.xlsx）")
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            data_io.write_workbook({splitter.sanitize_name(title, 31): result}, path)
            print(f"已导出：{path}")

    def ask_formatting_rule(self, columns):
        rule = dp.FormattingRule()
        if ask_yes_no("是否使用映射表替换枚举值", default=False):
            path = ask_file("请输入映射表路径（首列为原值，第二列为替换值）",
                            extensions=(".xlsx", ".xls", ".csv"))
            rule.mapping = data_io.read_mapping_table(path)
            print(f"已加载映射关系 {len(rule.mapping)} 条。")
        targets = ask_selection("请选择要格式化的字段", columns, multiple=True, allow_all=True)
        rule.decimal_places = ask_optional_int("请输入数值保留小数位数", 0, 10)
        rule.number_format = pick("请选择数值格式", NUMBER_FORMAT_OPTIONS)
        date_format = pick("请选择日期格式", DATE_FORMAT_OPTIONS)
        if date_format == "custom":
            while True:
                date_format = ask_text("请输入日期格式（如 %Y-%m-%d）")
                try:
                    pd.Timestamp("2000-01-02").strftime(date_format)
                    break
                except ValueError:
                    print("输入无效：日期格式不正确，请重新输入。")
        rule.date_format = date_format
        rule.string_processing_mode = pick("请选择字符串处理方式", STRING_MODE_OPTIONS)
        return rule, targets

    def format_data(self):
        self.require_data()
        rule, targets = self.ask_formatting_rule(list(self.df.columns))
        result = dp.apply_formatting(self.df, rule, targets)
        preview_text = result[targets].head(20).to_string(index=False)
        print(preview_text)
        self.record("数据格式化", preview_text)
        if ask_yes_no("是否将格式化结果应用到当前数据", default=True):
            self.set_df(result)
            print("格式化结果已应用到当前数据。")

    # ------------------------------------------------------------ 3. 数据内容清洗

    def menu_cleaning(self):
        return self.run_submenu("数据内容清洗", [
            ("1", "缺失值统计", self.missing_stats),
            ("2", "缺失值处理（删除或填充）", self.handle_missing),
            ("3", "异常值检测与处理（IQR）", self.handle_outliers),
            ("4", "Z-score 标准化", self.zscore),
        ])

    def missing_stats(self):
        self.require_data()
        info = dp.missing_statistics(self.df)
        fields_text = info["fields"].to_string(index=False)
        print("按字段统计：")
        print(fields_text)
        print(f"存在缺失值的记录数：{info['incomplete_records']} / {info['total_records']}")
        records_text = ""
        if not info["records"].empty:
            records_text = info["records"].head(20).to_string(index=False)
            print("存在缺失值的记录（前 20 条）：")
            print(records_text)
        self.record("缺失值统计", fields_text + "\n" + records_text)

    def handle_missing(self):
        self.require_data()
        mode = ask_option("请选择缺失值处理方式",
                          {"1": "删除含缺失值的记录", "2": "按字段填充缺失值"})
        columns = list(self.df.columns)
        if mode == "1":
            selected = ask_selection("请选择判断缺失的字段（支持多选）", columns,
                                     multiple=True, allow_all=True)
            before = len(self.df)
            result = dp.drop_missing_rows(self.df, selected)
            if not ask_yes_no(f"将删除 {before - len(result)} 条记录，是否继续", default=True):
                print("已取消删除。")
                return
            self.set_df(result)
            print(f"删除完成，当前剩余 {len(result)} 条记录。")
        else:
            missing_columns = [c for c in columns if self.df[c].isna().any()]
            if not missing_columns:
                print("当前数据不存在缺失值。")
                return
            column = ask_selection("请选择要填充的字段", missing_columns)[0]
            method = pick("请选择填充方式", FILL_OPTIONS)
            if method == "constant":
                value = read_input("请输入填充常量")
                result = dp.fill_missing_constant(self.df, column, value)
            else:
                result = dp.handle_missing_values_fill(self.df, column, method)
            self.set_df(result)
            print(f"字段『{column}』缺失值填充完成。")

    def handle_outliers(self):
        self.require_data()
        numeric = self.numeric_columns()
        if not numeric:
            raise ValueError("当前数据没有数值字段")
        column = ask_selection("请选择数值字段进行异常值检测", numeric)[0]
        outliers = analysis.detect_outliers_iqr(self.df, column)
        _, _, lower, upper = analysis.iqr_bounds(self.df[column])
        summary = (f"字段『{column}』IQR 下边界：{lower:.4f}，上边界：{upper:.4f}，"
                   f"异常值数量：{len(outliers)}")
        print(summary)
        if outliers.empty:
            print("未发现异常值。")
            self.record("异常值检测", summary)
            return
        detail = outliers.head(20).to_string()
        print("异常值记录（前 20 条）：")
        print(detail)
        self.record("异常值检测", summary + "\n" + detail)
        action = pick("请选择异常值处理方式", OUTLIER_OPTIONS)
        if action == "none":
            print("未对异常值进行处理。")
            return
        result = dp.handle_outliers(self.df, column, action, lower, upper)
        self.set_df(result)
        print("异常值处理完成。")

    def zscore(self):
        self.require_data()
        numeric = self.numeric_columns()
        if not numeric:
            raise ValueError("当前数据没有数值字段")
        column = ask_selection("请选择数值字段进行 Z-score 标准化", numeric)[0]
        result, mean, std = dp.zscore_normalize(self.df, column)
        text = f"字段『{column}』均值：{mean:.4f}，标准差：{std:.4f}，已生成列『{column}_Z分数』"
        print(text)
        self.record("Z-score 标准化", text)
        if ask_yes_no("是否将标准化结果应用到当前数据", default=True):
            self.set_df(result)

    # ------------------------------------------------------------ 4. 统计分析

    def menu_analysis(self):
        return self.run_submenu("统计分析", [
            ("1", "描述性统计", self.descriptive_stats),
            ("2", "数据分布分析（频数分布）", self.frequency_distribution),
            ("3", "相关系数分析", self.correlation),
        ])

    def descriptive_stats(self):
        self.require_data()
        column = ask_selection("请选择要统计的字段", list(self.df.columns))[0]
        stats = analysis.get_descriptive_stats(self.df, column)
        text = f"字段『{column}』描述性统计：\n" + format_descriptive(stats)
        print(text)
        self.record("描述性统计", text)

    def frequency_distribution(self):
        self.require_data()
        numeric = self.numeric_columns()
        if not numeric:
            raise ValueError("当前数据没有数值字段")
        column = ask_selection("请选择数值字段", numeric)[0]
        method = pick("请选择分箱方式", BINNING_OPTIONS)
        bins = ask_int("请输入分箱数量（2-100）", 2, 100, default=10)
        table = analysis.frequency_distribution(self.df, column, method, bins)
        text = table.to_string(index=False)
        print(text)
        self.record("频数分布", f"字段『{column}』\n" + text)

    def correlation(self):
        self.require_data()
        numeric = self.numeric_columns()
        if len(numeric) < 2:
            raise ValueError("至少需要两个数值字段才能计算相关系数")
        selected = ask_selection("请选择数值字段（至少两个，支持多选）", numeric,
                                 multiple=True, allow_all=True)
        if len(selected) < 2:
            raise ValueError("请至少选择两个数值字段")
        method = pick("请选择相关系数方法", CORRELATION_OPTIONS)
        matrix = analysis.correlation_matrix(self.df, selected, method)
        text = matrix.round(4).to_string()
        print(text)
        self.record("相关系数", text)

    # ------------------------------------------------------------ 5. 数据拆分与导出

    def menu_split(self):
        return self.run_submenu("数据拆分与导出", [
            ("1", "按分类字段拆分并导出 Excel 文件", self.split_export),
        ])

    def split_export(self):
        self.require_data()
        columns = list(self.df.columns)
        field = ask_selection("请选择拆分依据的分类字段", columns)[0]
        unique_count = self.df[field].nunique(dropna=False)
        if unique_count > 200 and not ask_yes_no(
                f"该字段包含 {unique_count} 个取值，将生成大量文件，是否继续", default=False):
            print("已取消导出。")
            return
        output_dir = ask_text(f"请输入导出目录（直接回车使用 {self.output_dir}）",
                              allow_empty=True) or self.output_dir
        rule = None
        targets = None
        if ask_yes_no("导出时是否应用格式化规则", default=False):
            rule, targets = self.ask_formatting_rule(columns)
        results = splitter.export_split(self.df, field, output_dir, rule, targets)
        lines = [f"共导出 {len(results)} 个文件到目录：{output_dir}"]
        for value, sheet_name, path in results:
            note = "" if sheet_name == str(value) else "（名称已调整）"
            lines.append(f"  取值『{value}』 -> 工作表『{sheet_name}』{note} -> {path}")
        text = "\n".join(lines)
        print(text)
        self.record("数据拆分导出", text)

    # ------------------------------------------------------------ 6. 历史记录

    def menu_history(self):
        return self.run_submenu("历史记录", [
            ("1", "查看历史记录列表", self.history_list),
            ("2", "查看某条历史结果", self.history_view),
            ("3", "保存某条历史结果到文件", self.history_save),
            ("4", "加载已保存的结果文件", self.history_load),
        ])

    def _ask_history_index(self):
        if len(self.history) == 0:
            raise ValueError("暂无历史记录")
        index = ask_int("请输入历史记录编号", 1, len(self.history))
        return index - 1

    def history_list(self):
        entries = self.history.entries()
        if not entries:
            print("暂无历史记录。")
            return
        for index, entry in enumerate(entries, start=1):
            saved = f"，已保存：{entry.saved_file_path}" if entry.saved_file_path else ""
            print(f"  {index}. [{entry.timestamp:%Y-%m-%d %H:%M:%S}] "
                  f"{entry.operation_type}（{entry.result_type}）{saved}")

    def history_view(self):
        index = self._ask_history_index()
        entry = self.history.get(index)
        print(f"--- {entry.operation_type}（{entry.timestamp:%Y-%m-%d %H:%M:%S}）---")
        print(entry.content)

    def history_save(self):
        index = self._ask_history_index()
        path = self.history.save(index, self.history_dir)
        print(f"结果已保存到：{path}")

    def history_load(self):
        path = ask_file("请输入已保存结果文件路径（.txt）", extensions=(".txt",))
        entry = self.history.add_loaded(path)
        print(f"已加载结果并加入历史记录：{entry.operation_type}")
        print(entry.content)
