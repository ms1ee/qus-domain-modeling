"""命令行交互界面：菜单导航、输入校验与各功能的交互流程。"""

import json
import os
import unicodedata

import analysis
import data_io
import data_processor as dp
import splitter
from data_io import DataIOError
from state import HistoryManager, to_jsonable

MAIN_MENU_TITLES = [
    "数据导入",
    "数据格式操作",
    "数据内容清洗",
    "统计分析",
    "数据拆分与导出",
    "历史记录",
]
DELIMITER_CHOICES = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符", "\t"), ("竖线 |", "|"), ("空格", " ")]
MARK_CHOICES = [("不加引号", "none"), ("单引号 '", "single"), ("双引号 \"", "double")]
NUMERIC_CHOICES = [("小数位保留", "decimal"), ("百分比", "percent"), ("科学计数法", "scientific")]
STRING_CHOICES = [
    ("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
    ("去除所有空格", "nospace"), ("过滤特殊字符", "filter"),
]
OUTLIER_CHOICES = [
    ("仅标记异常值", "mark"), ("截断至 IQR 边界", "clip"),
    ("替换为中位数", "median"), ("删除异常记录", "remove"),
]
FILL_CHOICES = [
    ("删除缺失记录", "delete"), ("均值填充（数值）", "mean"), ("中位数填充（数值）", "median"),
    ("众数填充（数值）", "mode"), ("自定义值填充（数值）", "custom"),
]
BIN_CHOICES = [("等宽分箱", "width"), ("等频分箱", "frequency")]
CORR_CHOICES = [("Pearson", "pearson"), ("Spearman", "spearman")]
DATE_CHOICES = [("日期 (YYYY-MM-DD)", False), ("日期时间 (YYYY-MM-DDTHH:MM:SS)", True)]


class JumpRequest(Exception):
    """用户输入 >编号 直接跳转到其他功能。"""

    def __init__(self, index):
        super().__init__(index)
        self.index = index


class ReturnToMain(Exception):
    """用户输入 m 返回主菜单。"""


def display_width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def print_table(headers, rows):
    str_rows = [[str(c) for c in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def line(cells):
        return " | ".join(cell + " " * (widths[i] - display_width(cell)) for i, cell in enumerate(cells))

    print(line(headers))
    print("-+-".join("-" * w for w in widths))
    for row in str_rows:
        print(line(row))


def fmt_num(value):
    try:
        if value != value:
            return "NaN"
        return f"{float(value):.4f}"
    except (TypeError, ValueError):
        return str(value)


class App:
    def __init__(self):
        self.sheets = {}
        self.active_sheet = None
        self.data = None
        self.format_rules = []
        self.history = HistoryManager()
        self.preview_rows = 10
        self.handlers = [
            self.menu_import,
            self.menu_format,
            self.menu_clean,
            self.menu_stats,
            self.menu_export,
            self.menu_history,
        ]

    # ------------------------------------------------------------ 输入工具

    def ask(self, prompt):
        while True:
            raw = input(prompt).strip()
            if raw.lower() == "m":
                raise ReturnToMain()
            if raw.startswith(">") and raw[1:].isdigit():
                number = int(raw[1:])
                if 1 <= number <= len(MAIN_MENU_TITLES):
                    raise JumpRequest(number - 1)
                print(f"跳转编号无效，请输入 >1 至 >{len(MAIN_MENU_TITLES)}。")
                continue
            return raw

    def ask_text(self, prompt, default=""):
        raw = self.ask(prompt)
        return raw if raw else default

    def ask_int(self, prompt, low, high, default=None):
        while True:
            raw = self.ask(prompt)
            if raw == "" and default is not None:
                return default
            try:
                value = int(raw)
            except ValueError:
                print(f"输入无效，请输入 {low} 至 {high} 之间的整数。")
                continue
            if low <= value <= high:
                return value
            print(f"输入超出范围，请输入 {low} 至 {high} 之间的整数。")

    def ask_float(self, prompt, minimum=None, default=None):
        while True:
            raw = self.ask(prompt)
            if raw == "" and default is not None:
                return default
            try:
                value = float(raw)
            except ValueError:
                print("输入无效，请输入数值。")
                continue
            if value != value or value in (float("inf"), float("-inf")):
                print("输入无效，请输入有限的数值。")
                continue
            if minimum is not None and value <= minimum:
                print(f"输入无效，数值必须大于 {minimum}。")
                continue
            return value

    def ask_yes_no(self, prompt, default=False):
        while True:
            raw = self.ask(prompt).lower()
            if raw == "":
                return default
            if raw in ("y", "yes", "是"):
                return True
            if raw in ("n", "no", "否"):
                return False
            print("输入无效，请输入 y 或 n。")

    def choose(self, title, labels, prompt="请输入编号"):
        print(f"\n=== {title} ===")
        for i, label in enumerate(labels, 1):
            print(f"  {i}. {label}")
        while True:
            raw = self.ask(f"{prompt}: ")
            if raw.isdigit() and 1 <= int(raw) <= len(labels):
                return int(raw) - 1
            print(f"输入无效，请输入 1 至 {len(labels)} 之间的编号。")

    def choose_from(self, title, choices):
        index = self.choose(title, [c[0] for c in choices])
        return choices[index][1]

    def run_submenu(self, title, actions):
        labels = [label for label, _ in actions] + ["返回主菜单"]
        while True:
            index = self.choose(title, labels)
            if index == len(actions):
                return
            actions[index][1]()

    def require_data(self):
        if self.data is None:
            print("尚未导入数据，请先在【数据导入】中导入数据。")
            return False
        return True

    def candidate_columns(self, kind="any", exclude=None):
        columns = [c for c in self.data.columns if c != exclude]
        if kind == "numeric":
            columns = [c for c in columns if data_io.is_numeric_column(self.data, c)]
        return columns

    def pick_column(self, title, kind="any", exclude=None):
        columns = self.candidate_columns(kind, exclude)
        if not columns:
            print("没有符合条件的字段。")
            return None
        index = self.choose(title, [str(c) for c in columns])
        return columns[index]

    def pick_columns(self, title, kind="any", min_count=1):
        columns = self.candidate_columns(kind)
        if len(columns) < min_count:
            print(f"可选字段不足，至少需要 {min_count} 个字段。")
            return None
        print(f"\n=== {title} ===")
        for i, column in enumerate(columns, 1):
            print(f"  {i}. {column}")
        while True:
            raw = self.ask("请输入字段编号（多个用英文逗号分隔）: ")
            try:
                indexes = [int(x.strip()) for x in raw.split(",") if x.strip()]
            except ValueError:
                print("输入无效，请输入数字编号。")
                continue
            if not indexes or any(not 1 <= i <= len(columns) for i in indexes):
                print("字段编号超出范围，请重新输入。")
                continue
            selected = list(dict.fromkeys(columns[i - 1] for i in indexes))
            if len(selected) < min_count:
                print(f"至少需要选择 {min_count} 个字段。")
                continue
            return selected

    def ask_file_path(self):
        while True:
            raw = self.ask("请输入 Excel 文件路径（.xlsx/.xls，输入 m 返回）: ")
            try:
                return data_io.validate_file_path(raw)
            except DataIOError as exc:
                print(f"输入错误：{exc}")

    def ask_encoding(self, default="utf-8-sig"):
        while True:
            raw = self.ask_text(f"请输入编码（默认 {default}）: ", default)
            try:
                return data_io.validate_encoding(raw)
            except DataIOError as exc:
                print(f"输入错误：{exc}")

    def ask_output_path(self, prompt, default):
        while True:
            path = self.ask_text(prompt, default)
            if os.path.exists(path):
                if not self.ask_yes_no(f"文件 {path} 已存在，是否覆盖? [y/N]: "):
                    continue
            return path

    def preview_frame(self, df):
        print(f"\n结果预览（共 {len(df)} 行，显示前 {min(self.preview_rows, len(df))} 行）:")
        print(df.head(self.preview_rows).to_string())

    def adopt(self, new_df, operation, summary):
        self.preview_frame(new_df)
        if self.ask_yes_no("是否用该结果替换当前数据? [y/N]: "):
            self.data = new_df.reset_index(drop=True)
            self.history.add(operation, summary)
            print("已更新当前数据。")
            return True
        print("已取消，当前数据未修改。")
        return False

    def maybe_apply_rules(self, parts):
        if not self.format_rules:
            return parts
        if not self.ask_yes_no("是否应用已配置的格式化规则导出? [Y/n]: ", default=True):
            return parts
        try:
            return {name: dp.apply_format_rules(df, self.format_rules) for name, df in parts.items()}
        except ValueError as exc:
            print(f"格式化规则应用失败：{exc}")
            return None

    # ------------------------------------------------------------ 主循环

    def run(self):
        print("=== 命令行数据预处理与分析工具 ===")
        print("提示：输入 m 返回主菜单；输入 >编号（如 >3）可直接跳转到其他功能。")
        pending = None
        while True:
            try:
                if pending is None:
                    index = self.choose("主菜单", MAIN_MENU_TITLES + ["退出程序"])
                    if index == len(MAIN_MENU_TITLES):
                        break
                else:
                    index, pending = pending, None
                self.handlers[index]()
            except JumpRequest as jump:
                pending = jump.index
            except ReturnToMain:
                pending = None
        print("感谢使用，再见！")

    # ------------------------------------------------------------ 数据导入

    def menu_import(self):
        self.run_submenu("数据导入", [
            ("导入 Excel 文件（选择工作表）", lambda: self.import_file(batch=False)),
            ("批量导入全部工作表", lambda: self.import_file(batch=True)),
            ("查看当前数据元数据", self.show_metadata),
            ("数据预览", self.preview_data),
            ("切换当前工作表", self.switch_sheet),
            ("设置预览行数", self.set_preview_rows),
        ])

    def import_file(self, batch):
        path = self.ask_file_path()
        try:
            sheet_names = data_io.list_sheets(path)
        except DataIOError as exc:
            print(f"错误：{exc}")
            return
        print(f"文件包含 {len(sheet_names)} 个工作表：{'、'.join(sheet_names)}")
        if batch:
            selected = sheet_names
        else:
            index = self.choose("选择要导入的工作表", sheet_names)
            selected = [sheet_names[index]]
        try:
            loaded = data_io.read_sheets(path, selected)
        except DataIOError as exc:
            print(f"错误：{exc}")
            return

        base = os.path.basename(path)
        last_key = None
        for name in selected:
            key = name
            counter = 1
            while key in self.sheets:
                counter += 1
                key = f"{base}|{name}" if counter == 2 else f"{base}|{name}|{counter}"
            self.sheets[key] = loaded[name]
            last_key = key
        self.active_sheet = last_key
        self.data = self.sheets[last_key].copy()
        print(f"已导入 {len(selected)} 个工作表，当前工作表：{last_key}")
        self.history.add("数据导入", f"导入文件 {base}，工作表：{'、'.join(selected)}")
        self.show_metadata()

    def show_metadata(self):
        if not self.require_data():
            return
        rows = data_io.build_metadata(self.data)
        print(f"\n当前工作表：{self.active_sheet}，记录数：{len(self.data)}，字段数：{len(self.data.columns)}")
        print_table(
            ["字段", "存储类型", "数据类型", "缺失比例", "唯一值数"],
            [[r["name"], r["dtype"], r["type_label"], f"{r['missing_ratio'] * 100:.2f}%", r["unique_count"]]
             for r in rows],
        )

    def preview_data(self):
        if not self.require_data():
            return
        print(f"\n数据预览（前 {min(self.preview_rows, len(self.data))} 行）:")
        print(self.data.head(self.preview_rows).to_string())

    def switch_sheet(self):
        if not self.sheets:
            print("尚未导入任何工作表。")
            return
        keys = list(self.sheets)
        index = self.choose("切换当前工作表", keys)
        if self.data is not None and not self.ask_yes_no("切换将丢弃当前未导出的修改，是否继续? [y/N]: "):
            return
        self.active_sheet = keys[index]
        self.data = self.sheets[keys[index]].copy()
        print(f"已切换到工作表：{self.active_sheet}")

    def set_preview_rows(self):
        self.preview_rows = self.ask_int("请输入预览行数（1-1000）: ", 1, 1000, default=self.preview_rows)
        print(f"预览行数已设置为 {self.preview_rows}。")

    # ------------------------------------------------------------ 数据格式操作

    def menu_format(self):
        self.run_submenu("数据格式操作", [
            ("行列转换：行转列", self.flow_row_to_column),
            ("行列转换：列转行（逐行模式）", self.flow_column_to_row),
            ("添加枚举值替换规则", self.add_enum_rule),
            ("添加数值格式化规则", self.add_numeric_rule),
            ("添加日期标准化规则", self.add_date_rule),
            ("添加字符串处理规则", self.add_string_rule),
            ("查看已配置的格式化规则", self.show_rules),
            ("清空格式化规则", self.clear_rules),
            ("预览格式化结果", self.preview_rules),
        ])

    def flow_row_to_column(self):
        if not self.require_data():
            return
        key = self.pick_column("选择聚合键字段（分组依据）")
        if key is None:
            return
        value = self.pick_column("选择值字段", exclude=key)
        if value is None:
            return
        join = self.ask_yes_no("是否将同一键的多个值合并为单个单元格（聚合模式）? [y/N]: ")
        delimiter = ","
        if join:
            delimiter = self.choose_from("选择合并分隔符", DELIMITER_CHOICES)
        prefix = self.ask_text("请输入前缀文本（可留空）: ")
        suffix = self.ask_text("请输入后缀文本（可留空）: ")
        connector = self.ask_text("请输入中间连接符（默认 _）: ", "_")
        try:
            result = dp.row_to_column(self.data, key, value, join_values=join, delimiter=delimiter,
                                      prefix=prefix, suffix=suffix, connector=connector)
        except ValueError as exc:
            print(f"转换失败：{exc}")
            return
        self.adopt(result, "行转列", f"聚合键={key}, 值字段={value}, 聚合={'是' if join else '否'}")

    def flow_column_to_row(self):
        if not self.require_data():
            return
        columns = self.pick_columns("选择要按行合并的字段")
        if not columns:
            return
        connector = self.ask_text("请输入附加连接符（紧接在逗号之后，可留空）: ")
        prefix = self.ask_text("请输入前缀文本（可留空）: ")
        suffix = self.ask_text("请输入后缀文本（可留空）: ")
        mark = self.choose_from("选择文本标记方式", MARK_CHOICES)
        print("注意：列转行的分隔符固定为英文逗号。")
        try:
            result = dp.column_to_row(self.data, columns, connector=connector, prefix=prefix,
                                      suffix=suffix, mark=mark)
        except ValueError as exc:
            print(f"转换失败：{exc}")
            return
        self.adopt(result, "列转行", f"字段={'、'.join(map(str, columns))}, 标记={mark}")

    def add_enum_rule(self):
        if not self.require_data():
            return
        column = self.pick_column("选择需要替换枚举值的字段")
        if column is None:
            return
        text = self.ask_text("请输入映射规则（格式：原值=新值；多组用分号分隔，如 男=M;女=F）: ")
        try:
            mapping = dp.parse_mapping_text(text)
        except ValueError as exc:
            print(f"输入错误：{exc}")
            return
        rule = {"kind": "enum", "column": column, "mapping": mapping}
        self.format_rules.append(rule)
        print(f"已添加规则：{dp.describe_rule(rule)}")
        self.history.add("添加格式化规则", dp.describe_rule(rule))

    def add_numeric_rule(self):
        if not self.require_data():
            return
        column = self.pick_column("选择数值字段", kind="numeric")
        if column is None:
            return
        decimals = self.ask_int("请输入小数位数（0-10，默认 2）: ", 0, dp.MAX_DECIMALS, default=2)
        mode = self.choose_from("选择数值格式化方式", NUMERIC_CHOICES)
        rule = {"kind": "numeric", "column": column, "decimals": decimals, "mode": mode}
        self.format_rules.append(rule)
        print(f"已添加规则：{dp.describe_rule(rule)}")
        self.history.add("添加格式化规则", dp.describe_rule(rule))

    def add_date_rule(self):
        if not self.require_data():
            return
        column = self.pick_column("选择日期字段")
        if column is None:
            return
        with_time = self.choose_from("选择 ISO 8601 输出格式", DATE_CHOICES)
        rule = {"kind": "date", "column": column, "with_time": with_time}
        self.format_rules.append(rule)
        print(f"已添加规则：{dp.describe_rule(rule)}")
        self.history.add("添加格式化规则", dp.describe_rule(rule))

    def add_string_rule(self):
        if not self.require_data():
            return
        column = self.pick_column("选择文本字段")
        if column is None:
            return
        mode = self.choose_from("选择字符串处理方式", STRING_CHOICES)
        rule = {"kind": "string", "column": column, "mode": mode}
        self.format_rules.append(rule)
        print(f"已添加规则：{dp.describe_rule(rule)}")
        self.history.add("添加格式化规则", dp.describe_rule(rule))

    def show_rules(self):
        if not self.format_rules:
            print("当前没有已配置的格式化规则。")
            return
        print("\n已配置的格式化规则：")
        for i, rule in enumerate(self.format_rules, 1):
            print(f"  {i}. {dp.describe_rule(rule)}")

    def clear_rules(self):
        self.format_rules = []
        print("已清空所有格式化规则。")

    def preview_rules(self):
        if not self.require_data():
            return
        if not self.format_rules:
            print("当前没有已配置的格式化规则。")
            return
        try:
            result = dp.apply_format_rules(self.data.head(self.preview_rows), self.format_rules)
        except ValueError as exc:
            print(f"格式化失败：{exc}")
            return
        print("\n格式化结果预览（仅预览，不修改当前数据）:")
        print(result.to_string())

    # ------------------------------------------------------------ 数据内容清洗

    def menu_clean(self):
        self.run_submenu("数据内容清洗", [
            ("缺失值统计（按记录）", self.clean_missing_stats),
            ("缺失值处理（删除/填充）", self.clean_missing_handle),
            ("IQR 异常值检测", self.clean_outlier_detect),
            ("异常值处理（标记/替换/删除）", self.clean_outlier_handle),
            ("Z-score 标准化与异常标记", self.clean_zscore),
        ])

    def clean_missing_stats(self):
        if not self.require_data():
            return
        summary = dp.missing_summary(self.data)
        print_table(
            ["指标", "数值"],
            [
                ["总记录数", summary["total_records"]],
                ["含缺失值的记录数", summary["missing_records"]],
                ["完整记录数", summary["complete_records"]],
                ["缺失记录比例", f"{summary['missing_ratio'] * 100:.2f}%"],
            ],
        )
        self.history.add("缺失值统计", f"缺失记录 {summary['missing_records']}/{summary['total_records']}", summary)

    def clean_missing_handle(self):
        if not self.require_data():
            return
        method = self.choose_from("选择缺失值处理方式", FILL_CHOICES)
        if method == "custom":
            value = self.ask_float("请输入自定义填充数值: ")
            method = f"custom:{value}"
            column = self.pick_column("选择要填充的数值字段", kind="numeric")
        elif method == "delete":
            column = self.pick_column("选择删除缺失值所依据的字段")
        else:
            column = self.pick_column("选择要填充的数值字段", kind="numeric")
        if column is None:
            return
        try:
            result = dp.handle_missing_values_fill(self.data, column, method)
        except ValueError as exc:
            print(f"处理失败：{exc}")
            return
        print(f"处理前记录数：{len(self.data)}，处理后记录数：{len(result)}")
        self.adopt(result, "缺失值处理", f"字段={column}, 方式={method}")

    def clean_outlier_detect(self):
        if not self.require_data():
            return
        column = self.pick_column("选择数值字段", kind="numeric")
        if column is None:
            return
        lower, upper, q1, q3 = analysis.iqr_bounds(self.data[column])
        outliers = analysis.detect_outliers_iqr(self.data, column)
        total = len(self.data)
        print(f"Q1={fmt_num(q1)}  Q3={fmt_num(q3)}  下界={fmt_num(lower)}  上界={fmt_num(upper)}")
        ratio = len(outliers) / total * 100 if total else 0.0
        print(f"异常值数量：{len(outliers)}（占比 {ratio:.2f}%）")
        if len(outliers):
            print(outliers.head(self.preview_rows).to_string())
        self.history.add(
            "IQR异常值检测",
            f"字段={column}, 异常值数量={len(outliers)}",
            {"lower": lower, "upper": upper, "q1": q1, "q3": q3, "count": len(outliers)},
        )

    def clean_outlier_handle(self):
        if not self.require_data():
            return
        column = self.pick_column("选择数值字段", kind="numeric")
        if column is None:
            return
        action = self.choose_from("选择异常值处理方式", OUTLIER_CHOICES)
        try:
            result = dp.handle_outliers(self.data, column, action)
        except ValueError as exc:
            print(f"处理失败：{exc}")
            return
        self.adopt(result, "异常值处理", f"字段={column}, 方式={action}")

    def clean_zscore(self):
        if not self.require_data():
            return
        column = self.pick_column("选择数值字段", kind="numeric")
        if column is None:
            return
        threshold = self.ask_float("请输入 Z-score 阈值（默认 3，必须大于 0）: ", minimum=0, default=3.0)
        try:
            result = dp.zscore_normalize(self.data, column, threshold)
        except ValueError as exc:
            print(f"处理失败：{exc}")
            return
        self.adopt(result, "Z-score标准化", f"字段={column}, 阈值={threshold}")

    # ------------------------------------------------------------ 统计分析

    def menu_stats(self):
        self.run_submenu("统计分析", [
            ("描述性统计", self.stats_descriptive),
            ("数据分布分析（频数分布表）", self.stats_distribution),
            ("字段相关系数", self.stats_correlation),
        ])

    def stats_descriptive(self):
        if not self.require_data():
            return
        column = self.pick_column("选择要统计的字段")
        if column is None:
            return
        stats = analysis.get_descriptive_stats(self.data, column)
        print(f"\n字段 [{column}] 描述性统计:")
        if "mean" in stats:
            print_table(
                ["指标", "数值"],
                [
                    ["均值", fmt_num(stats["mean"])],
                    ["中位数", fmt_num(stats["median"])],
                    ["标准差", fmt_num(stats["std"])],
                    ["极差", fmt_num(stats["range"])],
                    ["25% 分位数", fmt_num(stats["quartiles"]["25%"])],
                    ["75% 分位数", fmt_num(stats["quartiles"]["75%"])],
                ],
            )
        else:
            print(f"唯一值数量：{stats['unique_count']}    众数：{stats['mode']}")
            print_table(
                ["取值", "频数", "频率"],
                [[k, stats["counts"][k], f"{stats['frequencies'][k] * 100:.2f}%"] for k in stats["counts"]],
            )
        self.history.add("描述性统计", f"字段={column}", stats)

    def stats_distribution(self):
        if not self.require_data():
            return
        column = self.pick_column("选择数值字段", kind="numeric")
        if column is None:
            return
        bins = self.ask_int("请输入分箱数（2-100，默认 10）: ", 2, 100, default=10)
        method = self.choose_from("选择分箱方式", BIN_CHOICES)
        try:
            table = analysis.frequency_distribution(self.data, column, bins=bins, method=method)
        except ValueError as exc:
            print(f"统计失败：{exc}")
            return
        print(f"\n字段 [{column}] 频数分布:")
        print(table.to_string(index=False))
        self.history.add("频数分布", f"字段={column}, 分箱数={bins}, 方式={method}", table)

    def stats_correlation(self):
        if not self.require_data():
            return
        columns = self.pick_columns("选择数值字段（至少两个）", kind="numeric", min_count=2)
        if not columns:
            return
        method = self.choose_from("选择相关系数方法", CORR_CHOICES)
        try:
            corr = analysis.correlation_matrix(self.data, columns, method=method)
        except ValueError as exc:
            print(f"计算失败：{exc}")
            return
        print(f"\n相关系数矩阵（{method}）:")
        print(corr.round(4).to_string())
        self.history.add("相关系数", f"字段={'、'.join(columns)}, 方法={method}", corr)

    # ------------------------------------------------------------ 数据拆分与导出

    def menu_export(self):
        self.run_submenu("数据拆分与导出", [
            ("按字段拆分并导出 Excel（每个取值一个工作表）", self.export_split_excel),
            ("按字段拆分并批量导出 CSV", self.export_split_csv),
            ("导出当前数据为 CSV", self.export_current_csv),
            ("导出当前数据为 Excel", self.export_current_excel),
        ])

    def export_split_excel(self):
        if not self.require_data():
            return
        field = self.pick_column("选择拆分字段（分类字段）")
        if field is None:
            return
        try:
            parts, notices = splitter.split_by_field(self.data, field)
        except ValueError as exc:
            print(f"拆分失败：{exc}")
            return
        for notice in notices:
            print(f"提示：{notice}")
        parts = self.maybe_apply_rules(parts)
        if parts is None:
            return
        path = self.ask_output_path("请输入输出文件路径（默认 split_output.xlsx）: ", "split_output.xlsx")
        try:
            saved = data_io.export_excel(parts, path)
        except DataIOError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"已导出 {len(parts)} 个工作表到：{saved}")
        self.history.add("拆分导出Excel", f"字段={field}, 工作表数={len(parts)}, 文件={saved}")

    def export_split_csv(self):
        if not self.require_data():
            return
        field = self.pick_column("选择拆分字段（分类字段）")
        if field is None:
            return
        try:
            parts, notices = splitter.split_by_field(self.data, field)
        except ValueError as exc:
            print(f"拆分失败：{exc}")
            return
        for notice in notices:
            print(f"提示：{notice}")
        parts = self.maybe_apply_rules(parts)
        if parts is None:
            return
        delimiter = self.choose_from("选择 CSV 分隔符", DELIMITER_CHOICES)
        encoding = self.ask_encoding()
        directory = self.ask_text("请输入输出目录（默认 csv_output）: ", "csv_output")
        try:
            paths = data_io.export_csv_batch(parts, directory, delimiter, encoding)
        except DataIOError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"已导出 {len(paths)} 个 CSV 文件到目录：{directory}")
        self.history.add("批量导出CSV", f"字段={field}, 文件数={len(paths)}, 目录={directory}")

    def export_current_csv(self):
        if not self.require_data():
            return
        data = self.maybe_apply_rules({"数据": self.data})
        if data is None:
            return
        delimiter = self.choose_from("选择 CSV 分隔符", DELIMITER_CHOICES)
        encoding = self.ask_encoding()
        path = self.ask_output_path("请输入输出文件路径（默认 output.csv）: ", "output.csv")
        try:
            saved = data_io.export_csv(data["数据"], path, delimiter, encoding)
        except DataIOError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"已导出：{saved}")
        self.history.add("导出CSV", f"文件={saved}")

    def export_current_excel(self):
        if not self.require_data():
            return
        parts = self.maybe_apply_rules({"数据": self.data})
        if parts is None:
            return
        path = self.ask_output_path("请输入输出文件路径（默认 output.xlsx）: ", "output.xlsx")
        try:
            saved = data_io.export_excel(parts, path)
        except DataIOError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"已导出：{saved}")
        self.history.add("导出Excel", f"文件={saved}")

    # ------------------------------------------------------------ 历史记录

    def menu_history(self):
        self.run_submenu("历史记录", [
            ("查看历史记录列表", self.history_list),
            ("查看某条历史记录的结果", self.history_detail),
            ("保存历史结果到文件（JSON）", self.history_save),
            ("从文件加载历史结果", self.history_load),
        ])

    def history_list(self):
        entries = self.history.entries
        if not entries:
            print("暂无历史记录。")
            return
        print_table(
            ["编号", "时间", "操作", "摘要", "是否有结果"],
            [[e["id"], e["time"], e["operation"], e["summary"], "是" if e["result"] is not None else "否"]
             for e in entries],
        )

    def history_detail(self):
        entries = self.history.entries
        if not entries:
            print("暂无历史记录。")
            return
        entry_id = self.ask_int(f"请输入记录编号（1-{len(entries)}）: ", 1, len(entries))
        entry = self.history.get(entry_id)
        if entry is None:
            print("未找到该记录。")
            return
        print(f"\n[{entry['id']}] {entry['time']} {entry['operation']}：{entry['summary']}")
        if entry["result"] is None:
            print("该记录没有保存详细结果。")
        else:
            print(json.dumps(to_jsonable(entry["result"]), ensure_ascii=False, indent=2))

    def history_save(self):
        if not self.history.entries:
            print("暂无历史记录可保存。")
            return
        path = self.ask_output_path("请输入保存路径（默认 history.json）: ", "history.json")
        try:
            self.history.save(path)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"历史记录已保存到：{path}")

    def history_load(self):
        path = self.ask_text("请输入历史记录文件路径: ")
        if not os.path.isfile(path):
            print(f"文件不存在：{path}")
            return
        try:
            count = self.history.load(path)
        except (OSError, ValueError) as exc:
            print(f"加载失败：{exc}")
            return
        print(f"已加载 {count} 条历史记录。")
