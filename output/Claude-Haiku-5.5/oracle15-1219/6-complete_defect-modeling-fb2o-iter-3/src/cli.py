"""Interactive command-line interface with menus, navigation and validation."""

import pandas as pd

import analysis as an
import data_import as di
import data_processor as dp
import splitting as sp
import transform as tr
from history import OperationHistory

SECTION_KEYS = ("1", "2", "3", "4", "5", "6")
MAIN_MENU = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]
DELIMITERS = [(",", "逗号"), (";", "分号"), ("\t", "制表符"),
              (" ", "空格"), ("\n", "换行"), ("|", "竖线")]
MARKING_OPTIONS = [("single", "单引号 '"), ("double", '双引号 "'), ("none", "不加引号")]
NUMBER_FORMAT_OPTIONS = [("decimal", "小数（四舍五入）"), ("percent", "百分比"),
                         ("scientific", "科学计数法")]
DATE_FORMAT_OPTIONS = [("%Y-%m-%d", "YYYY-MM-DD"), ("%Y/%m/%d", "YYYY/MM/DD"),
                       ("%Y年%m月%d日", "YYYY年MM月DD日"), ("%Y%m%d", "YYYYMMDD")]
STRING_MODE_OPTIONS = [("upper", "转为大写"), ("lower", "转为小写"),
                       ("title", "首字母大写"), ("strip_spaces", "去除所有空格"),
                       ("filter_special", "过滤特殊字符")]
FILL_OPTIONS = [("mean", "均值填充（数值字段）"), ("median", "中位数填充（数值字段）"),
                ("mode", "众数填充"), ("ffill", "前向填充"), ("bfill", "后向填充"),
                ("zero", "零值/空字符串填充")]
OUTLIER_OPTIONS = [("mark", "标记异常值（新增标记列）"), ("clip", "截断到IQR边界"),
                   ("median", "替换为非异常值的中位数")]
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class NavigationSignal(BaseException):
    """Raised when the user issues a navigation command."""


class BackToMain(NavigationSignal):
    pass


class JumpTo(NavigationSignal):
    def __init__(self, target):
        super().__init__(target)
        self.target = target


class QuitProgram(NavigationSignal):
    pass


def _check_navigation(text):
    command = text.lower()
    if command == "b":
        raise BackToMain()
    if command == "q":
        raise QuitProgram()
    if command == "h":
        raise JumpTo("6")
    if len(command) == 2 and command[0] == "j" and command[1] in SECTION_KEYS:
        raise JumpTo(command[1])


class ConsoleApp:
    def __init__(self):
        self.file_path = None
        self.workbook = {}
        self.selected_sheets = []
        self.current_sheet = None
        self.current_df = None
        self.preview_rows = 5
        self.mapping = None
        self.mapping_path = None
        self.formatting_rule = None
        self.history = OperationHistory()
        self.sections = {
            "1": self.section_import,
            "2": self.section_format,
            "3": self.section_clean,
            "4": self.section_stats,
            "5": self.section_export,
            "6": self.section_history,
        }

    # ------------------------------------------------------------ input helpers

    def ask(self, prompt):
        text = input(prompt).strip()
        _check_navigation(text)
        return text

    def ask_choice(self, prompt, valid):
        while True:
            text = self.ask(prompt)
            if text in valid:
                return text
            print(f"[错误] 输入无效，请输入以下选项之一：{'/'.join(valid)}")

    def ask_int(self, prompt, min_value, max_value, default=None, allow_empty=False):
        while True:
            text = self.ask(prompt)
            if text == "":
                if default is not None:
                    return default
                if allow_empty:
                    return None
                print("[错误] 输入不能为空。")
                continue
            try:
                value = int(text)
            except ValueError:
                print("[错误] 请输入整数。")
                continue
            if value < min_value or value > max_value:
                print(f"[错误] 请输入 {min_value} 到 {max_value} 之间的整数。")
                continue
            return value

    def ask_yes_no(self, prompt):
        return self.ask_choice(prompt + "(y/n): ", ["y", "n", "Y", "N"]).lower() == "y"

    def ask_text(self, prompt, required=True, default=""):
        while True:
            text = self.ask(prompt)
            if text:
                return text
            if not required:
                return default
            print("[错误] 输入不能为空。")

    def pick_option(self, title, options, allow_skip=False):
        """Show numbered options and return the chosen value (None when skipped)."""
        print(title)
        for index, (_, label) in enumerate(options, 1):
            print(f"  {index}. {label}")
        valid = [str(i) for i in range(1, len(options) + 1)]
        if allow_skip:
            print("  0. 跳过")
            valid.insert(0, "0")
        choice = self.ask_choice("请输入编号: ", valid)
        if choice == "0":
            return None
        return options[int(choice) - 1][0]

    def pick_field(self, df, prompt="请选择字段（输入编号或字段名）: ", numeric_only=False):
        columns = [c for c in df.columns if not numeric_only or is_numeric_series_safe(df[c])]
        if not columns:
            print("[错误] 当前数据中没有符合条件的字段。")
            return None
        print("可选字段：")
        for index, column in enumerate(columns, 1):
            print(f"  {index}. {column}")
        lookup = {str(c): c for c in columns}
        while True:
            text = self.ask(prompt)
            if text.isdigit() and 1 <= int(text) <= len(columns):
                return columns[int(text) - 1]
            if text in lookup:
                return lookup[text]
            print("[错误] 字段不存在，请重新输入。")

    def pick_fields(self, df, prompt):
        columns = list(df.columns)
        lookup = {str(c): c for c in columns}
        print("可选字段：")
        for index, column in enumerate(columns, 1):
            print(f"  {index}. {column}")
        while True:
            text = self.ask(prompt).replace("，", ",")
            parts = [p.strip() for p in text.split(",") if p.strip()]
            selected = []
            valid = bool(parts)
            for part in parts:
                if part.isdigit() and 1 <= int(part) <= len(columns):
                    column = columns[int(part) - 1]
                elif part in lookup:
                    column = lookup[part]
                else:
                    valid = False
                    break
                if column not in selected:
                    selected.append(column)
            if valid:
                return selected
            print("[错误] 字段选择无效，请重新输入。")

    def pick_delimiter(self):
        options = DELIMITERS + [(None, "自定义分隔符")]
        choice = self.pick_option("请选择分隔符：", options)
        if choice is not None:
            return choice
        while True:
            custom = self.ask("请输入自定义分隔符: ")
            if custom:
                return custom
            print("[错误] 分隔符不能为空。")

    def _get_data(self):
        if self.current_df is None:
            print("[错误] 尚未导入数据，请先执行【数据导入】。")
            return None
        return self.current_df

    def set_current_df(self, df):
        self.current_df = df
        if self.current_sheet is not None:
            self.workbook[self.current_sheet] = df

    def commit(self, operation, result):
        self.set_current_df(result)
        self.history.add(operation, result)
        print(f"[完成] {operation} 已应用到当前工作表（{result.shape[0]} 行 × {result.shape[1]} 列）。")
        print(result.head(self.preview_rows).to_string(index=False))

    def show_transform_result(self, operation, result):
        print(result.head(self.preview_rows).to_string(index=False))
        self.history.add(operation, result)
        print(f"[完成] {operation}结果共 {len(result)} 行。")
        if self.ask_yes_no("是否将该结果设为当前工作数据"):
            self.set_current_df(result)

    @staticmethod
    def _parse_indexes(text, total):
        indexes = []
        for part in text.replace("，", ",").split(","):
            part = part.strip()
            if not part.isdigit():
                raise ValueError(f"无效的工作表编号：{part or '空'}")
            number = int(part)
            if not 1 <= number <= total:
                raise ValueError(f"工作表编号超出范围：{number}")
            if number - 1 not in indexes:
                indexes.append(number - 1)
        if not indexes:
            raise ValueError("请输入至少一个工作表编号。")
        return indexes

    def submenu(self, title, items):
        while True:
            print(f"\n---------- {title} ----------")
            for index, (label, _) in enumerate(items, 1):
                print(f"{index}. {label}")
            print("0. 返回主菜单")
            print("导航: b 返回主菜单 | jN 跳转到主菜单第N项 | h 操作历史 | q 退出")
            text = self.ask("请选择操作编号: ")
            if text == "0":
                return
            if not (text.isdigit() and 1 <= int(text) <= len(items)):
                print("[错误] 无效的操作编号，请重新输入。")
                continue
            action = items[int(text) - 1][1]
            try:
                action()
            except EOFError:
                raise
            except Exception as exc:
                print(f"[错误] 操作失败：{exc}")

    def select_main(self):
        print("\n========== 数据预处理与分析工具 ==========")
        for key, label in MAIN_MENU:
            print(f"{key}. {label}")
        print("0. 退出程序")
        print("导航: b 返回主菜单 | jN 直接跳转到第N项功能 | h 操作历史 | q 退出")
        return self.ask_choice("请选择功能编号: ", ["0"] + list(SECTION_KEYS))

    def run(self):
        pending = None
        while True:
            try:
                key = pending if pending else self.select_main()
                pending = None
                if key == "0":
                    break
                self.sections[key]()
            except JumpTo as signal:
                pending = signal.target
            except BackToMain:
                pending = None
            except QuitProgram:
                break
            except (EOFError, KeyboardInterrupt):
                print()
                break
        print("程序已退出。")

    # ------------------------------------------------------------ 1. data import

    def section_import(self):
        self.submenu("数据导入", [
            ("导入Excel文件（选择/批量选择工作表）", self.import_file),
            ("查看数据元数据", self.show_metadata),
            ("数据预览", self.show_preview),
            ("切换当前工作表", self.switch_sheet),
            ("设置预览行数", self.set_preview_rows),
        ])

    def import_file(self):
        while True:
            path = self.ask("请输入Excel文件路径（.xlsx/.xls）: ").strip("\"'")
            try:
                info = di.get_file_info(path)
                break
            except ValueError as exc:
                print(f"[错误] {exc}")
        names = info["sheetNames"]
        print(f"文件：{info['fileName']}  格式：{info['format']}  工作表数量：{info['worksheetCount']}")
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        while True:
            text = self.ask("请选择工作表编号（多个用逗号分隔，输入 all 批量导入全部）: ")
            try:
                if text.lower() == "all":
                    selected = list(names)
                else:
                    selected = [names[i] for i in self._parse_indexes(text, len(names))]
                break
            except ValueError as exc:
                print(f"[错误] {exc}")
        workbook = di.load_worksheets(path, selected)
        self.file_path = info["filePath"]
        self.workbook = workbook
        self.selected_sheets = selected
        self.current_sheet = selected[0]
        self.current_df = workbook[selected[0]]
        print("导入完成：")
        for name in selected:
            sheet = di.get_worksheet_info(name, workbook[name])
            print(f"  {sheet['name']}: {sheet['rowCount']} 行 × {sheet['columnCount']} 列")
        print(f"当前工作表：{self.current_sheet}")

    def show_metadata(self):
        df = self._get_data()
        if df is None:
            return
        report = di.build_metadata_report(df)
        print(f"工作表：{self.current_sheet}  生成时间：{report['generatedAt']:%Y-%m-%d %H:%M:%S}"
              f"  字段数：{report['fieldCount']}")
        table = pd.DataFrame([
            {
                "字段名": field["name"],
                "数据类型": TYPE_LABELS.get(field["dataType"], field["dataType"]),
                "缺失比例": f"{field['missingValueProportion']:.2%}",
            }
            for field in report["fields"]
        ])
        print(table.to_string(index=False))

    def show_preview(self):
        df = self._get_data()
        if df is None:
            return
        print(f"当前工作表：{self.current_sheet}，共 {len(df)} 行，预览前 {self.preview_rows} 行：")
        print(di.preview_data(df, self.preview_rows).to_string(index=False))

    def switch_sheet(self):
        if self._get_data() is None:
            return
        if len(self.selected_sheets) <= 1:
            print("当前仅导入了一个工作表，无需切换。")
            return
        chosen = self.pick_option("请选择要切换的工作表：",
                                  [(name, name) for name in self.selected_sheets])
        self.current_sheet = chosen
        self.current_df = self.workbook[chosen]
        print(f"已切换到工作表：{chosen}")

    def set_preview_rows(self):
        self.preview_rows = self.ask_int("请输入预览行数（1-1000）: ", 1, 1000)
        print(f"预览行数已设置为 {self.preview_rows}。")

    # ------------------------------------------------------------ 2. formatting

    def section_format(self):
        self.submenu("数据格式操作", [
            ("行转列（按键字段聚合）", self.do_row_to_column),
            ("列转行（逐行模式）", self.do_column_to_row),
            ("枚举值替换（加载映射表）", self.do_enum_replace),
            ("数值格式化（小数位/百分比/科学计数法）", self.do_number_format),
            ("日期标准化", self.do_date_standardize),
            ("字符串处理", self.do_string_process),
            ("设置综合格式化规则", self.do_set_rule),
        ])

    def do_row_to_column(self):
        df = self._get_data()
        if df is None:
            return
        key = self.pick_field(df, "请选择聚合键字段: ")
        if key is None:
            return
        value = self.pick_field(df, "请选择值字段: ")
        if value is None:
            return
        delimiter = self.pick_delimiter()
        connector = self.ask("请输入连接符（回车默认为 ':'）: ") or ":"
        prefix = self.ask("请输入前缀文本（可留空）: ")
        suffix = self.ask("请输入后缀文本（可留空）: ")
        result = tr.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
        self.show_transform_result("行转列", result)

    def do_column_to_row(self):
        df = self._get_data()
        if df is None:
            return
        columns = self.pick_fields(df, "请选择要转换的字段（多个用逗号分隔，编号或名称均可）: ")
        delimiter = self.pick_delimiter()
        connector = self.ask("请输入字段名与值之间的连接符（回车默认 '='）: ") or "="
        prefix = self.ask("请输入前缀文本（可留空）: ")
        suffix = self.ask("请输入后缀文本（可留空）: ")
        marking = self.pick_option("请选择文本标记方式：", MARKING_OPTIONS)
        result = tr.column_to_row(df, columns, delimiter, connector, prefix, suffix, marking)
        self.show_transform_result("列转行", result)

    def do_enum_replace(self):
        df = self._get_data()
        if df is None:
            return
        path = self.ask_text("请输入映射表路径（.xlsx/.xls/.csv，第一列原值、第二列新值）: ").strip("\"'")
        mapping = dp.load_mapping_table(path)
        field = self.pick_field(df, "请选择需要替换的字段: ")
        if field is None:
            return
        self.mapping = mapping
        self.mapping_path = path
        print(f"映射表已加载，共 {len(mapping)} 条规则。")
        result = dp.replace_enum_values(df, field, mapping)
        self.commit("枚举值替换", result)

    def do_number_format(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择数值字段: ", numeric_only=True)
        if field is None:
            return
        places = self.ask_int("请输入小数位数（0-10）: ", 0, 10)
        number_format = self.pick_option("请选择数值格式：", NUMBER_FORMAT_OPTIONS)
        result = dp.format_numeric(df, field, places, number_format)
        self.commit("数值格式化", result)

    def do_date_standardize(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择日期字段: ")
        if field is None:
            return
        date_format = self.pick_option("请选择目标日期格式：", DATE_FORMAT_OPTIONS)
        result = dp.standardize_dates(df, field, date_format)
        self.commit("日期标准化", result)

    def do_string_process(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择字符串字段: ")
        if field is None:
            return
        mode = self.pick_option("请选择字符串处理方式：", STRING_MODE_OPTIONS)
        result = dp.process_strings(df, field, mode)
        self.commit("字符串处理", result)

    def do_set_rule(self):
        decimal_places = self.ask_int("请输入小数位数（0-10，回车跳过）: ", 0, 10, allow_empty=True)
        number_format = self.pick_option("请选择数值格式（可跳过）：", NUMBER_FORMAT_OPTIONS, allow_skip=True)
        date_format = self.pick_option("请选择日期格式（可跳过）：", DATE_FORMAT_OPTIONS, allow_skip=True)
        string_mode = self.pick_option("请选择字符串处理方式（可跳过）：", STRING_MODE_OPTIONS, allow_skip=True)
        use_mapping = False
        if self.mapping is not None:
            use_mapping = self.ask_yes_no("是否在规则中包含已加载的枚举映射表")
        rule = dp.FormattingRule(
            decimal_places=decimal_places,
            number_format=number_format,
            date_format=date_format,
            string_processing_mode=string_mode,
            mapping=self.mapping if use_mapping else None,
        )
        self.formatting_rule = rule
        print("综合格式化规则已设置：")
        print(f"  小数位数: {rule.decimal_places}")
        print(f"  数值格式: {rule.number_format}")
        print(f"  日期格式: {rule.date_format}")
        print(f"  字符串处理: {rule.string_processing_mode}")
        print(f"  枚举映射: {'是' if rule.mapping else '否'}")
        df = self._get_data()
        if df is not None and self.ask_yes_no("是否立即将该规则应用到当前工作数据"):
            self.commit("应用格式化规则", dp.apply_formatting_rule(df, rule))

    # ------------------------------------------------------------ 3. cleaning

    def section_clean(self):
        self.submenu("数据内容清洗", [
            ("缺失值统计（字段/记录维度）", self.do_missing_stats),
            ("删除缺失值", self.do_drop_missing),
            ("缺失值填充", self.do_fill_missing),
            ("IQR异常值检测", self.do_detect_outliers),
            ("异常值处理（标记/替换）", self.do_handle_outliers),
            ("Z-score标准化", self.do_zscore),
        ])

    def do_missing_stats(self):
        df = self._get_data()
        if df is None:
            return
        stats = dp.missing_value_statistics(df)
        print("字段维度缺失统计：")
        print(stats["field_stats"].to_string(index=False))
        print(f"记录维度：共 {stats['total_records']} 条，含缺失值记录 "
              f"{stats['records_with_missing']} 条，占比 {stats['record_missing_ratio']:.2%}")
        self.history.add("缺失值统计", stats["field_stats"])

    def do_drop_missing(self):
        df = self._get_data()
        if df is None:
            return
        mode = self.pick_option("请选择删除方式：", [
            ("any", "删除包含任意缺失值的记录"),
            ("field", "仅删除指定字段缺失的记录"),
        ])
        if mode == "field":
            field = self.pick_field(df, "请选择字段: ")
            if field is None:
                return
            result = dp.drop_missing_values(df, field)
        else:
            result = dp.drop_missing_values(df)
        print(f"删除前 {len(df)} 行，删除后 {len(result)} 行。")
        self.commit("删除缺失值", result)

    def do_fill_missing(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择需要填充的字段: ")
        if field is None:
            return
        method = self.pick_option("请选择填充方式：", FILL_OPTIONS)
        result = dp.handle_missing_values_fill(df, field, method)
        self.commit("缺失值填充", result)

    def do_detect_outliers(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择数值字段: ", numeric_only=True)
        if field is None:
            return
        lower, upper = an.iqr_bounds(df, field)
        outliers = an.detect_outliers_iqr(df, field)
        print(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
        print(f"检测到异常值记录 {len(outliers)} 条。")
        if not outliers.empty:
            print(outliers.head(self.preview_rows).to_string(index=False))
        self.history.add("IQR异常值检测", outliers)

    def do_handle_outliers(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择数值字段: ", numeric_only=True)
        if field is None:
            return
        mode = self.pick_option("请选择异常值处理方式：", OUTLIER_OPTIONS)
        result = dp.handle_outliers(df, field, mode)
        self.commit("异常值处理", result)

    def do_zscore(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择数值字段: ", numeric_only=True)
        if field is None:
            return
        result = an.zscore_normalize(df, field)
        self.commit("Z-score标准化", result)

    # ------------------------------------------------------------ 4. statistics

    def section_stats(self):
        self.submenu("统计分析", [
            ("描述性统计", self.do_descriptive),
            ("数据分布分析（频数分布/分箱）", self.do_frequency),
            ("相关系数矩阵（Pearson/Spearman）", self.do_correlation),
        ])

    def do_descriptive(self):
        df = self._get_data()
        if df is None:
            return
        column = self.pick_field(df, "请选择要统计的字段: ")
        if column is None:
            return
        stats = an.get_descriptive_stats(df, column)
        if "mean" in stats:
            print(f"字段 {column} 描述性统计（数值型）：")
            print(f"  均值: {stats['mean']:.4f}")
            print(f"  中位数: {stats['median']:.4f}")
            print(f"  标准差: {stats['std']:.4f}")
            print(f"  极差: {stats['range']:.4f}")
            print(f"  25%分位数(Q1): {stats['quartiles']['25%']:.4f}")
            print(f"  75%分位数(Q3): {stats['quartiles']['75%']:.4f}")
        else:
            keys = list(stats["counts"].keys())
            table = pd.DataFrame({
                "取值": keys,
                "频数": [stats["counts"][k] for k in keys],
                "频率": [f"{stats['frequencies'][k]:.2%}" for k in keys],
            })
            print(f"字段 {column} 描述性统计（分类型）：")
            print(table.to_string(index=False))
            print(f"  众数: {stats['mode']}")
            print(f"  唯一值数量: {stats['unique_count']}")
        self.history.add("描述性统计", stats)

    def do_frequency(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择数值字段: ", numeric_only=True)
        if field is None:
            return
        method = self.pick_option("请选择分箱方式：", [
            ("width", "等宽分箱"),
            ("frequency", "等频分箱"),
        ])
        bins = self.ask_int("请输入分箱数量（1-100，回车默认 10）: ", 1, 100, default=10)
        table = an.frequency_distribution(df, field, method, bins)
        print(table.to_string(index=False))
        self.history.add("频数分布", table)

    def do_correlation(self):
        df = self._get_data()
        if df is None:
            return
        method = self.pick_option("请选择相关系数方法：", [
            ("pearson", "Pearson"),
            ("spearman", "Spearman"),
        ])
        corr = an.correlation_matrix(df, method)
        print(corr.round(4).to_string())
        self.history.add("相关系数矩阵", corr)

    # ------------------------------------------------------------ 5. export

    def section_export(self):
        self.submenu("数据拆分与导出", [
            ("按字段值拆分并导出为Excel文件", self.do_split_export),
            ("导出当前工作数据为Excel文件", self.do_export_current),
        ])

    def do_split_export(self):
        df = self._get_data()
        if df is None:
            return
        field = self.pick_field(df, "请选择拆分字段: ")
        if field is None:
            return
        folder = self.ask_text("请输入导出文件夹路径（回车默认 export_output）: ",
                               required=False, default="export_output").strip("\"'")
        rule = None
        if self.formatting_rule is not None and self.ask_yes_no("是否应用已配置的格式化规则"):
            rule = self.formatting_rule
        exported = sp.split_and_export(df, field, folder, rule)
        print(f"拆分完成，共导出 {len(exported)} 个文件：")
        for file_path, sheet_name in exported:
            print(f"  文件: {file_path}  工作表: {sheet_name}")
        self.history.add("数据拆分导出", exported)

    def do_export_current(self):
        df = self._get_data()
        if df is None:
            return
        path = self.ask_text("请输入导出文件路径（回车默认 export_output.xlsx）: ",
                             required=False, default="export_output.xlsx").strip("\"'")
        saved = sp.export_dataframe(df, path, sheet_name=self.current_sheet or "数据")
        print(f"已导出：{saved}")
        self.history.add("导出当前数据", df)

    # ------------------------------------------------------------ 6. history

    def section_history(self):
        self.submenu("操作历史", [
            ("查看历史记录列表", self.do_list_history),
            ("查看某条历史结果详情", self.do_view_history),
            ("保存某条历史结果为Excel/CSV", self.do_save_history_result),
            ("保存历史记录到JSON文件", self.do_save_history_json),
            ("从JSON文件加载历史记录", self.do_load_history_json),
        ])

    def do_list_history(self):
        entries = self.history.entries()
        if not entries:
            print("暂无历史记录。")
            return
        for index, entry in enumerate(entries, 1):
            print(f"{index}. [{entry.timestamp:%Y-%m-%d %H:%M:%S}] {entry.operationType}")

    def _ask_history_index(self):
        total = len(self.history)
        if total == 0:
            print("暂无历史记录。")
            return None
        return self.ask_int(f"请输入历史记录编号（1-{total}）: ", 1, total) - 1

    def do_view_history(self):
        index = self._ask_history_index()
        if index is None:
            return
        entry = self.history.get(index)
        print(f"[{entry.timestamp:%Y-%m-%d %H:%M:%S}] {entry.operationType}")
        print(entry.resultSnapshot)

    def do_save_history_result(self):
        index = self._ask_history_index()
        if index is None:
            return
        path = self.ask_text("请输入保存路径（.xlsx 或 .csv）: ").strip("\"'")
        saved = self.history.save_result(index, path)
        print(f"已保存：{saved}")

    def do_save_history_json(self):
        path = self.ask_text("请输入JSON文件保存路径: ").strip("\"'")
        count = self.history.save_json(path)
        print(f"已保存 {count} 条历史记录到：{path}")

    def do_load_history_json(self):
        path = self.ask_text("请输入JSON文件路径: ").strip("\"'")
        count = self.history.load_json(path)
        print(f"已加载 {count} 条历史记录（仅可查看摘要，不含表格数据）。")


def is_numeric_series_safe(series):
    return an.is_numeric_series(series)
