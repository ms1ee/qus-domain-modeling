"""命令行交互界面与状态管理。"""

import os
from datetime import datetime

import pandas as pd

import analysis
import data_processor as dp
import excel_io
import split_export as se
from data_processor import FormattingRule
from history import OperationHistory

MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
]
MENU_KEYS = {key for key, _ in MENU_ITEMS}

SEPARATOR_OPTIONS = [
    ("1", ",", "逗号"),
    ("2", ";", "分号"),
    ("3", " ", "空格"),
    ("4", "\t", "制表符"),
    ("5", "", "无"),
]
STRING_MODE_LABELS = [
    ("upper", "英文转大写"),
    ("lower", "英文转小写"),
    ("title", "首字母大写"),
    ("trim", "去除首尾及多余空格"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符"),
]
NUMERIC_MODE_LABELS = [
    ("decimal", "小数位格式化"),
    ("percent", "百分比"),
    ("scientific", "科学计数法"),
]
QUOTE_LABELS = [
    ("none", "不加引号"),
    ("double", "双引号"),
    ("single", "单引号"),
    ("minimal", "仅需要时加双引号"),
]
TYPE_LABELS = {dp.NUMERIC: "数值型", dp.CATEGORICAL: "分类型", dp.DATE: "日期型"}


class NavSignal(Exception):
    """全局导航信号：返回主菜单、切换功能或退出。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class Session:
    """会话状态：数据集、当前数据集、格式化规则、操作历史。"""

    def __init__(self):
        self.started_at = datetime.now()
        self.datasets = {}
        self.current_name = None
        self.preview_rows = 10
        self.rules = []
        self.history = OperationHistory(
            max_entries=200, results_dir=os.path.join("output", "results")
        )

    @property
    def df(self):
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def add_dataset(self, name, df, make_current=True):
        self.datasets[name] = df
        if make_current:
            self.current_name = name


# ---------------------------------------------------------------------------
# 输入工具（所有输入均校验，错误时给出中文提示）
# ---------------------------------------------------------------------------

def ask(prompt, default=None, allow_empty=False):
    while True:
        raw = input(prompt).strip()
        low = raw.lower()
        if low == "q":
            raise NavSignal("quit")
        if low == "m":
            raise NavSignal("main")
        if low == "h":
            raise NavSignal("6")
        if len(raw) == 2 and raw[0] == "#" and raw[1] in MENU_KEYS:
            raise NavSignal(raw[1])
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt, lo, hi, default=None):
    while True:
        raw = ask(prompt, default=None if default is None else str(default))
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if lo <= value <= hi:
            return value
        print(f"输入超出范围，请输入 {lo} 到 {hi} 之间的整数。")


def ask_float(prompt, lo, hi, default=None):
    while True:
        raw = ask(prompt, default=None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if lo <= value <= hi:
            return value
        print(f"输入超出范围，请输入 {lo} 到 {hi} 之间的数字。")


def ask_yes_no(prompt, default=False):
    hint = "[y/n，默认 y]" if default else "[y/n，默认 n]"
    while True:
        raw = ask(f"{prompt} {hint}: ", default="y" if default else "n").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_separator(prompt, allow_auto=False):
    """选择分隔符/连接符。allow_auto 为 True 时输入 0 返回 None（自动识别）。"""
    print(prompt)
    for key, _, label in SEPARATOR_OPTIONS:
        print(f"  {key}. {label}")
    print("  6. 自定义")
    if allow_auto:
        print("  0. 自动识别（逗号/分号/空格/制表符）")
    while True:
        raw = ask("请选择: ")
        if allow_auto and raw == "0":
            return None
        for key, value, _ in SEPARATOR_OPTIONS:
            if raw == key:
                return value
        if raw == "6":
            return ask("请输入自定义字符串: ")
        print("无效的选择，请重新输入。")


def _candidates(df, numeric=False):
    return [c for c in df.columns
            if not numeric or dp.classify_column(df[c]) == dp.NUMERIC]


def _print_candidates(cands, df):
    for i, col in enumerate(cands, 1):
        print(f"  {i}. {col}  [{TYPE_LABELS[dp.classify_column(df[col])]}]")


def _resolve(raw, cands):
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(cands):
            return cands[idx - 1]
        return None
    for col in cands:
        if str(col) == raw:
            return col
    return None


def ask_column(df, prompt="请选择字段", numeric=False):
    cands = _candidates(df, numeric)
    if not cands:
        print("没有符合条件的字段。")
        return None
    _print_candidates(cands, df)
    while True:
        raw = ask(f"{prompt}（输入序号或字段名）: ")
        col = _resolve(raw, cands)
        if col is not None:
            return col
        print("字段选择无效，请重新输入。")


def ask_columns(df, prompt="请选择字段", numeric=False, min_count=1):
    cands = _candidates(df, numeric)
    if len(cands) < min_count:
        print(f"可选字段不足 {min_count} 个。")
        return None
    _print_candidates(cands, df)
    while True:
        raw = ask(f"{prompt}（多个字段用逗号分隔）: ")
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        selected = []
        valid = True
        for part in parts:
            col = _resolve(part, cands)
            if col is None:
                print(f"字段 '{part}' 无效，请重新输入。")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if not valid:
            continue
        if len(selected) < min_count:
            print(f"至少需要选择 {min_count} 个字段。")
            continue
        return selected


def ask_numeric_setting():
    print("数值格式化方式:")
    for i, (_, label) in enumerate(NUMERIC_MODE_LABELS, 1):
        print(f"  {i}. {label}")
    mode = NUMERIC_MODE_LABELS[ask_int("请选择格式 (1-3): ", 1, 3) - 1][0]
    places = ask_int("请输入保留小数位数 (0-10，默认 2): ", 0, 10, default=2)
    return mode, places


def ask_date_setting():
    print("  1. ISO 8601 标准格式 (YYYY-MM-DD)")
    print("  2. 自定义格式")
    if ask_int("请选择日期格式 (1-2): ", 1, 2) == 1:
        return "ISO"
    while True:
        fmt = ask("请输入自定义日期格式（如 %Y年%m月%d日）: ")
        if "%" in fmt:
            return fmt
        print("自定义格式需包含 % 占位符，请重新输入。")


def ask_string_setting():
    for i, (_, label) in enumerate(STRING_MODE_LABELS, 1):
        print(f"  {i}. {label}")
    return STRING_MODE_LABELS[ask_int("请选择处理方式 (1-6): ", 1, 6) - 1][0]


def ask_enum_mapping():
    path = ask("请输入映射表文件路径（.csv/.xlsx，首行为表头，首列原值、次列新值）: ").strip('"')
    if not os.path.isfile(path):
        print("映射表文件不存在。")
        return None
    try:
        mapping = dp.load_mapping_file(path)
    except Exception as exc:  # noqa: BLE001
        print(f"映射表加载失败: {exc}")
        return None
    print(f"已加载映射 {len(mapping)} 条。")
    return mapping


def print_table(df):
    print(df.to_string(index=False))


# ---------------------------------------------------------------------------
# 应用主体
# ---------------------------------------------------------------------------

class App:
    def __init__(self):
        self.s = Session()
        self.handlers = {
            "1": self.import_menu,
            "2": self.format_menu,
            "3": self.clean_menu,
            "4": self.stats_menu,
            "5": self.export_menu,
            "6": self.history_menu,
        }

    # ----- 通用 -----

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        print("提示：任意输入处可输入 m 返回主菜单，h 查看操作历史，q 退出，#1~#6 直接切换功能。")
        pending = None
        while True:
            try:
                if pending is None:
                    key = self.show_main_menu()
                    if key == "0":
                        break
                else:
                    key, pending = pending, None
                self.handlers[key]()
            except NavSignal as nav:
                if nav.target == "quit":
                    break
                if nav.target == "main":
                    pending = None
                else:
                    pending = nav.target
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                break
        print("再见！")

    def show_main_menu(self):
        print("\n========== 主菜单 ==========")
        for key, label in MENU_ITEMS:
            print(f"  {key}. {label}")
        print("  0. 退出程序")
        while True:
            raw = ask("请选择功能编号: ")
            if raw == "0" or raw in self.handlers:
                return raw
            print("无效的功能编号，请重新输入。")

    def submenu(self, title, items):
        while True:
            print(f"\n----- {title} -----")
            for key, label, _ in items:
                print(f"  {key}. {label}")
            print("  0. 返回主菜单")
            raw = ask("请选择操作编号: ")
            if raw == "0":
                return
            for key, _, func in items:
                if raw == key:
                    try:
                        func()
                    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
                        print(f"操作失败: {exc}")
                    break
            else:
                print("无效的操作编号，请重新输入。")

    def need_df(self):
        df = self.s.df
        if df is None:
            print("当前没有可用数据，请先导入 Excel 文件。")
        return df

    def finish_operation(self, op_name, new_df):
        """处理结果写回数据集，并询问是否保存文件。"""
        if ask_yes_no("是否用处理结果覆盖当前数据集？（选否则另存为新数据集）", default=True):
            self.s.datasets[self.s.current_name] = new_df
        else:
            self.s.add_dataset(f"{self.s.current_name}|{op_name}", new_df)
        print(f"处理完成，当前数据集共 {len(new_df)} 行、{new_df.shape[1]} 列。")
        print(new_df.head(self.s.preview_rows).to_string(index=False))
        self.record_with_save(op_name, new_df)

    def record_with_save(self, op_name, df):
        path = ""
        if ask_yes_no("是否将结果保存为 CSV 文件？", default=False):
            path = self.s.history.save_result(df, op_name)
            print(f"结果已保存: {path}")
        self.s.history.record(op_name, path)

    # ----- 1. 数据导入 -----

    def import_menu(self):
        self.submenu("数据导入", [
            ("1", "导入 Excel 文件", self.import_file),
            ("2", "查看当前数据元数据", self.show_metadata),
            ("3", "预览当前数据", self.preview_data),
            ("4", "切换当前数据集", self.switch_dataset),
        ])

    def import_file(self):
        path = ask("请输入 Excel 文件路径 (.xlsx/.xls): ").strip('"')
        if not os.path.isfile(path):
            print("文件不存在，请检查路径后重新输入。")
            return
        try:
            info = excel_io.get_workbook_info(path)
        except (ValueError, RuntimeError) as exc:
            print(f"无法读取文件: {exc}")
            return
        except Exception as exc:  # noqa: BLE001
            print(f"读取文件失败: {exc}")
            return
        names = info["sheetNames"]
        print(f"文件格式: {info['fileFormat']}，共 {info['sheetCount']} 个工作表:")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        mode = ask_int("请选择导入方式 1.单个工作表 2.批量导入全部工作表 (1-2): ", 1, 2)
        if mode == 1:
            idx = ask_int(f"请输入工作表序号 (1-{len(names)}): ", 1, len(names))
            selected = [names[idx - 1]]
        else:
            selected = names
        try:
            frames = excel_io.read_sheets(path, selected)
        except Exception as exc:  # noqa: BLE001
            print(f"读取工作表失败: {exc}")
            return
        base = os.path.splitext(os.path.basename(path))[0]
        first_key = None
        for name in selected:
            key = f"{base}:{name}"
            frame = frames[name]
            self.s.add_dataset(key, frame, make_current=False)
            if first_key is None:
                first_key = key
            print(f"已导入 [{name}]: {len(frame)} 行 × {frame.shape[1]} 列")
        self.s.current_name = first_key
        self.s.history.record("导入Excel", os.path.abspath(path))
        self.show_metadata()
        self.preview_data()

    def show_metadata(self):
        df = self.need_df()
        if df is None:
            return
        print(f"\n当前数据集: {self.s.current_name}")
        print(f"记录数: {len(df)}，字段数: {df.shape[1]}")
        meta = dp.describe_fields(df)
        table = pd.DataFrame({
            "字段名": meta["field"],
            "数据类型": meta["data_type"].map(TYPE_LABELS),
            "缺失比例": meta["missing_ratio"].map(lambda v: f"{v:.2%}"),
        })
        print_table(table)

    def preview_data(self):
        df = self.need_df()
        if df is None:
            return
        n = ask_int(f"请输入预览行数 (1-1000，默认 {self.s.preview_rows}): ",
                    1, 1000, default=self.s.preview_rows)
        self.s.preview_rows = n
        print(df.head(n).to_string(index=False))

    def switch_dataset(self):
        if not self.s.datasets:
            print("暂无数据集，请先导入数据。")
            return
        names = list(self.s.datasets)
        for i, name in enumerate(names, 1):
            mark = " (当前)" if name == self.s.current_name else ""
            print(f"  {i}. {name}{mark}")
        idx = ask_int(f"请选择数据集序号 (1-{len(names)}): ", 1, len(names))
        self.s.current_name = names[idx - 1]
        print(f"已切换到: {self.s.current_name}")

    # ----- 2. 数据格式操作 -----

    def format_menu(self):
        self.submenu("数据格式操作", [
            ("1", "行转列（按关键字段聚合）", self.row_to_column_op),
            ("2", "列转行（按分隔符拆分）", self.column_to_row_op),
            ("3", "枚举值替换", self.enum_replace_op),
            ("4", "数值格式化", self.numeric_format_op),
            ("5", "日期标准化", self.date_op),
            ("6", "字符串处理", self.string_op),
        ])

    def row_to_column_op(self):
        df = self.need_df()
        if df is None:
            return
        key = ask_column(df, "请选择聚合关键字段")
        if key is None:
            return
        value = ask_column(df, "请选择值字段")
        if value is None:
            return
        if key == value:
            print("聚合关键字段与值字段不能相同。")
            return
        connector = ask_separator("请选择值之间的连接符:")
        prefix = ask("请输入前缀文本（可直接回车留空）: ", allow_empty=True)
        suffix = ask("请输入后缀文本（可直接回车留空）: ", allow_empty=True)
        result = dp.row_to_column(df, key, value, connector=connector, prefix=prefix, suffix=suffix)
        self.finish_operation("行转列", result)

    def column_to_row_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择需要拆分的字段")
        if col is None:
            return
        delimiter = ask_separator("请选择拆分分隔符:", allow_auto=True)
        if delimiter is None:
            detected = dp.detect_delimiter(df[col])
            if detected is None:
                print("未识别到分隔符，将保持原值不拆分。")
            else:
                print(f"自动识别分隔符: {dp.DELIMITER_NAMES[detected]}")
        print("文本标记模式:")
        for i, (_, label) in enumerate(QUOTE_LABELS, 1):
            print(f"  {i}. {label}")
        quote = QUOTE_LABELS[ask_int("请选择标记模式 (1-4): ", 1, 4) - 1][0]
        prefix = ask("请输入前缀文本（可直接回车留空）: ", allow_empty=True)
        suffix = ask("请输入后缀文本（可直接回车留空）: ", allow_empty=True)
        result = dp.column_to_row(df, col, delimiter=delimiter, prefix=prefix,
                                  suffix=suffix, quote_mode=quote)
        self.finish_operation("列转行", result)

    def enum_replace_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择需要替换的字段")
        if col is None:
            return
        mapping = ask_enum_mapping()
        if mapping is None:
            return
        result = dp.replace_enum_values(df, col, mapping)
        self.finish_operation("枚举值替换", result)

    def numeric_format_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择数值字段", numeric=True)
        if col is None:
            return
        mode, places = ask_numeric_setting()
        result = dp.format_numeric(df, col, mode, places)
        self.finish_operation("数值格式化", result)

    def date_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择日期字段")
        if col is None:
            return
        fmt = ask_date_setting()
        result = dp.standardize_dates(df, col, fmt)
        self.finish_operation("日期标准化", result)

    def string_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择字符串字段")
        if col is None:
            return
        mode = ask_string_setting()
        result = dp.process_strings(df, col, mode)
        self.finish_operation("字符串处理", result)

    # ----- 3. 数据内容清洗 -----

    def clean_menu(self):
        self.submenu("数据内容清洗", [
            ("1", "缺失值统计", self.missing_stats_op),
            ("2", "缺失值处理（删除/填充）", self.missing_handle_op),
            ("3", "异常值检测（IQR）", self.iqr_op),
            ("4", "Z-score 标准化", self.zscore_op),
            ("5", "异常值处理（标记/删除/替换/截断）", self.outlier_handle_op),
        ])

    def missing_stats_op(self):
        df = self.need_df()
        if df is None:
            return
        by_field = dp.missing_summary_by_field(df)
        table = by_field.copy()
        table["missing_ratio"] = table["missing_ratio"].map(lambda v: f"{v:.2%}")
        table.columns = ["字段名", "缺失数量", "缺失比例"]
        print("按字段统计:")
        print_table(table)
        by_record = dp.missing_summary_by_record(df)
        total = len(df)
        with_missing = int((by_record["missing_count"] > 0).sum())
        ratio = with_missing / total if total else 0.0
        print(f"存在缺失值的记录数: {with_missing} / {total} ({ratio:.2%})")
        distribution = by_record["missing_count"].value_counts().sort_index()
        print("按记录统计（缺失字段数 -> 记录数）:")
        for missing_n, rec_n in distribution.items():
            print(f"  缺失 {missing_n} 个字段: {rec_n} 条记录")
        self.s.history.record("缺失值统计")

    def missing_handle_op(self):
        df = self.need_df()
        if df is None:
            return
        print("  1. 删除含缺失值的记录")
        print("  2. 填充缺失值")
        action = ask_int("请选择处理方式 (1-2): ", 1, 2)
        if action == 1:
            scope = ask_int("删除范围: 1.任一字段存在缺失 2.指定字段存在缺失 (1-2): ", 1, 2)
            cols = None
            if scope == 2:
                col = ask_column(df, "请选择需要检查的字段")
                if col is None:
                    return
                cols = [col]
            result = dp.drop_missing_rows(df, cols)
            print(f"已删除 {len(df) - len(result)} 条记录。")
            self.finish_operation("删除缺失值记录", result)
            return
        col = ask_column(df, "请选择需要填充的字段")
        if col is None:
            return
        print("  1. 均值  2. 中位数  3. 众数  4. 前向填充  5. 后向填充  6. 填充0  7. 自定义常量")
        choice = ask_int("请选择填充方式 (1-7): ", 1, 7)
        if choice == 7:
            value = ask("请输入填充常量: ", allow_empty=True)
            result = dp.fill_missing_constant(df, col, value)
        else:
            methods = ["mean", "median", "mode", "ffill", "bfill", "zero"]
            result = dp.handle_missing_values_fill(df, col, methods[choice - 1])
        self.finish_operation("缺失值填充", result)

    def iqr_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择数值字段", numeric=True)
        if col is None:
            return
        lower, upper = analysis.iqr_bounds(df, col)
        outliers = analysis.detect_outliers_iqr(df, col)
        print(f"IQR 正常范围: [{lower:.4f}, {upper:.4f}]")
        print(f"异常值数量: {len(outliers)}（占比 {len(outliers) / len(df):.2%}）")
        if len(outliers):
            print(outliers.head(20).to_string(index=False))
        self.record_with_save("IQR异常值检测", outliers)

    def zscore_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择数值字段", numeric=True)
        if col is None:
            return
        threshold = ask_float("请输入 Z-score 阈值 (0.1-10，默认 3): ", 0.1, 10, default=3)
        z = analysis.zscore_series(df, col)
        flagged = int((z.abs() > threshold).sum())
        print(f"|Z| > {threshold} 的记录数: {flagged}")
        result = df.copy()
        result[f"{col}_zscore"] = z.round(4)
        self.finish_operation("Z-score标准化", result)

    def outlier_handle_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择数值字段", numeric=True)
        if col is None:
            return
        print("  1. IQR  2. Z-score")
        method = ["iqr", "zscore"][ask_int("请选择检测方法 (1-2): ", 1, 2) - 1]
        print("  1. 标记（新增标记列）  2. 删除记录  3. 中位数替换  4. 边界截断")
        handling = ["mark", "remove", "median", "cap"][ask_int("请选择处理方式 (1-4): ", 1, 4) - 1]
        default_threshold = analysis.IQR_K if method == "iqr" else analysis.ZSCORE_THRESHOLD
        threshold = ask_float(f"请输入阈值（默认 {default_threshold}）: ", 0.1, 100,
                              default=default_threshold)
        result, count = analysis.handle_outliers(df, col, method, handling, threshold)
        print(f"检测到异常值 {count} 个。")
        self.finish_operation("异常值处理", result)

    # ----- 4. 统计分析 -----

    def stats_menu(self):
        self.submenu("统计分析", [
            ("1", "描述性统计", self.desc_op),
            ("2", "数据分布（频数分布）", self.freq_op),
            ("3", "相关系数分析", self.corr_op),
        ])

    def desc_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择需要统计的字段")
        if col is None:
            return
        stats = analysis.get_descriptive_stats(df, col)
        if "counts" in stats:
            keys = list(stats["counts"].keys())
            table = pd.DataFrame({
                "value": keys,
                "count": [stats["counts"][k] for k in keys],
                "frequency": [stats["frequencies"][k] for k in keys],
            })
            display = table.copy()
            display["frequency"] = display["frequency"].map(lambda v: f"{v:.2%}")
            print_table(display)
            modes_text = ", ".join(str(m) for m in stats["mode"])
            print(f"众数: {modes_text}")
            print(f"唯一值数量: {stats['unique_count']}")
            self.record_with_save("描述性统计", table)
        else:
            q = stats["quartiles"]
            print(f"均值: {stats['mean']:.4f}")
            print(f"中位数: {stats['median']:.4f}")
            print(f"标准差(样本): {stats['std']:.4f}")
            print(f"极差: {stats['range']:.4f}")
            print(f"25% 分位数 (Q1): {q['25%']:.4f}")
            print(f"75% 分位数 (Q3): {q['75%']:.4f}")
            self.s.history.record("描述性统计")

    def freq_op(self):
        df = self.need_df()
        if df is None:
            return
        col = ask_column(df, "请选择数值字段", numeric=True)
        if col is None:
            return
        print("  1. 等宽分箱  2. 等频分箱")
        method = ["equal_width", "equal_frequency"][ask_int("请选择分箱方式 (1-2): ", 1, 2) - 1]
        bins = ask_int("请输入分箱数 (2-100，默认 10): ", 2, 100, default=10)
        table = analysis.frequency_distribution(df, col, method, bins)
        print(table.to_string(index=False))
        self.record_with_save("频数分布", table)

    def corr_op(self):
        df = self.need_df()
        if df is None:
            return
        cols = ask_columns(df, "请选择需要分析相关性的数值字段", numeric=True, min_count=2)
        if cols is None:
            return
        print("  1. Pearson  2. Spearman")
        method = ["pearson", "spearman"][ask_int("请选择相关系数方法 (1-2): ", 1, 2) - 1]
        matrix = analysis.correlation_matrix(df, cols, method)
        rounded = matrix.round(4)
        print(rounded.to_string())
        self.record_with_save("相关系数分析", rounded.rename_axis("field").reset_index())

    # ----- 5. 数据拆分与导出 -----

    def export_menu(self):
        self.submenu("数据拆分与导出", [
            ("1", "按字段拆分并导出为多个 Excel 文件", self.export_excel_op),
            ("2", "按字段拆分并批量导出 CSV", self.export_csv_op),
            ("3", "添加格式化规则", self.add_rule_op),
            ("4", "查看/清空格式化规则", self.rules_op),
        ])

    def _print_groups(self, groups):
        print("拆分结果:")
        for key, frame in groups.items():
            print(f"  {key}: {len(frame)} 行")

    def _print_files(self, files):
        print("导出文件:")
        for f in files:
            print(f"  [{f.format}] 工作表/名称: {f.worksheet_name} -> {f.file_path}")

    def _rules_for_export(self):
        if not self.s.rules:
            return None
        if ask_yes_no(f"是否应用已配置的 {len(self.s.rules)} 条格式化规则？", default=False):
            return list(self.s.rules)
        return None

    def export_excel_op(self):
        df = self.need_df()
        if df is None:
            return
        field = ask_column(df, "请选择拆分字段")
        if field is None:
            return
        groups = se.split_by_field(df, field)
        self._print_groups(groups)
        rules = self._rules_for_export()
        out_dir = ask("请输入输出目录（默认 output/excel）: ", default="output/excel")
        files = se.export_split_excel(groups, out_dir, rules)
        self._print_files(files)
        self.s.history.record("拆分导出Excel", files[0].file_path if files else "")

    def export_csv_op(self):
        df = self.need_df()
        if df is None:
            return
        field = ask_column(df, "请选择拆分字段")
        if field is None:
            return
        groups = se.split_by_field(df, field)
        self._print_groups(groups)
        delimiter = ask_separator("请选择 CSV 分隔符:")
        if not delimiter:
            print("CSV 分隔符不能为空，已使用逗号。")
            delimiter = ","
        rules = self._rules_for_export()
        out_dir = ask("请输入输出目录（默认 output/csv）: ", default="output/csv")
        files = se.export_csv_batch(groups, out_dir, delimiter=delimiter, rules=rules)
        self._print_files(files)
        self.s.history.record("批量导出CSV", files[0].file_path if files else "")

    def add_rule_op(self):
        df = self.need_df()
        if df is None:
            return
        print("  1. 枚举替换  2. 数值格式化  3. 日期标准化  4. 字符串处理")
        kind = ask_int("请选择规则类型 (1-4): ", 1, 4)
        col = ask_column(df, "请选择应用规则的字段", numeric=(kind == 2))
        if col is None:
            return
        if kind == 1:
            mapping = ask_enum_mapping()
            if mapping is None:
                return
            rule = FormattingRule(column=col, format_type="enum", mapping=mapping)
        elif kind == 2:
            mode, places = ask_numeric_setting()
            rule = FormattingRule(column=col, format_type="numeric",
                                  numeric_mode=mode, decimal_places=places)
        elif kind == 3:
            fmt = ask_date_setting()
            rule = FormattingRule(column=col, format_type="date", date_format=fmt)
        else:
            mode = ask_string_setting()
            rule = FormattingRule(column=col, format_type="string", string_mode=mode)
        self.s.rules.append(rule)
        print(f"已添加规则: {rule.describe()}")

    def rules_op(self):
        if not self.s.rules:
            print("暂无格式化规则。")
            return
        for i, rule in enumerate(self.s.rules, 1):
            print(f"  {i}. {rule.describe()}")
        if ask_int("输入 1 清空所有规则，输入 0 返回 (0-1): ", 0, 1) == 1:
            self.s.rules.clear()
            print("格式化规则已清空。")

    # ----- 6. 操作历史 -----

    def history_menu(self):
        self.submenu("操作历史", [
            ("1", "查看历史记录", self.history_list),
            ("2", "查看某条历史结果", self.history_view),
            ("3", "保存历史记录到 JSON 文件", self.history_save),
            ("4", "从 JSON 文件加载历史记录", self.history_load),
            ("5", "加载结果 CSV 到当前数据集", self.load_result_csv),
        ])

    def history_list(self):
        print(f"会话开始时间: {self.s.started_at:%Y-%m-%d %H:%M:%S}")
        entries = self.s.history.entries()
        if not entries:
            print("暂无操作历史。")
            return
        for i, entry in enumerate(entries, 1):
            result = entry.result_path or "无"
            print(f"  {i}. [{entry.timestamp}] {entry.operation_name}  结果文件: {result}")

    def history_view(self):
        entries = self.s.history.entries()
        if not entries:
            print("暂无操作历史。")
            return
        idx = ask_int(f"请输入记录序号 (1-{len(entries)}): ", 1, len(entries))
        entry = entries[idx - 1]
        print(f"操作: {entry.operation_name}  时间: {entry.timestamp}")
        if entry.result_path and os.path.isfile(entry.result_path):
            frame = OperationHistory.load_result(entry.result_path)
            print(f"结果共 {len(frame)} 行、{frame.shape[1]} 列，前 {self.s.preview_rows} 行:")
            print(frame.head(self.s.preview_rows).to_string(index=False))
        else:
            print("该记录没有可用的结果文件。")

    def history_save(self):
        path = ask("请输入保存路径（默认 output/history.json）: ", default="output/history.json").strip('"')
        count = self.s.history.save_to_file(path)
        print(f"已保存 {count} 条历史记录到: {os.path.abspath(path)}")

    def history_load(self):
        path = ask("请输入历史记录 JSON 文件路径: ").strip('"')
        if not os.path.isfile(path):
            print("文件不存在，请检查路径。")
            return
        count = self.s.history.load_from_file(path)
        print(f"已加载 {count} 条历史记录。")

    def load_result_csv(self):
        path = ask("请输入结果 CSV 文件路径: ").strip('"')
        if not os.path.isfile(path):
            print("文件不存在，请检查路径。")
            return
        frame = OperationHistory.load_result(path)
        name = f"结果:{os.path.splitext(os.path.basename(path))[0]}"
        self.s.add_dataset(name, frame)
        print(f"已加载为当前数据集 [{name}]，共 {len(frame)} 行、{frame.shape[1]} 列。")


def run():
    """启动命令行应用。"""
    App().run()
