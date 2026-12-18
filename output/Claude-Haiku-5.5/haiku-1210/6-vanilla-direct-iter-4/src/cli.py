"""命令行交互界面模块：菜单系统、输入校验（中文提示）与功能调度。"""
import codecs
import datetime as dt
import os
import re

import pandas as pd

from . import analysis, data_loader, data_processor, exporter
from .history import HistoryManager

OUTPUT_DIR = "outputs"
ERROR_PREFIX = "输入错误："

DELIMITER_NAMES = {
    "comma": ",", "逗号": ",",
    "semicolon": ";", "分号": ";",
    "space": " ", "空格": " ",
    "tab": "\t", "制表符": "\t",
}
STAT_LABELS = {"mean": "均值", "median": "中位数", "std": "标准差", "range": "极差"}


class BackToMain(Exception):
    """返回主菜单信号。"""


class ExitProgram(Exception):
    """退出程序信号。"""


# ------------------------------------------------------------------ 输入工具

def ask(prompt):
    """读取输入：'m' 返回主菜单，'q' 退出程序。"""
    value = input(prompt).strip()
    if value.lower() == "m":
        raise BackToMain()
    if value.lower() == "q":
        raise ExitProgram()
    return value


def ask_text(prompt, default=None, allow_empty=False):
    hint = f"（默认 {default}）" if default not in (None, "") else ""
    while True:
        raw = ask(f"{prompt}{hint}：")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print(ERROR_PREFIX + "输入不能为空，请重新输入。")
            continue
        return raw


def ask_path(prompt, default=None):
    raw = ask_text(prompt, default=default)
    return raw.strip().strip('"').strip("'")


def ask_int(prompt, minimum=None, maximum=None, default=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}：")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print(ERROR_PREFIX + "请输入整数。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(ERROR_PREFIX + "输入的数值超出允许范围，请重新输入。")
            continue
        return value


def ask_float(prompt, minimum=None, default=None):
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = ask(f"{prompt}{hint}：")
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print(ERROR_PREFIX + "请输入数字。")
            continue
        if minimum is not None and value < minimum:
            print(ERROR_PREFIX + "输入的数值超出允许范围，请重新输入。")
            continue
        return value


def ask_choice(prompt, options):
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        raw = ask(f"{prompt}（输入编号）：")
        if raw in options:
            return raw
        print(ERROR_PREFIX + "请输入有效的编号。")


def ask_yes_no(prompt):
    while True:
        raw = ask(f"{prompt} (y/n)：").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print(ERROR_PREFIX + "请输入 y 或 n。")


def ask_encoding(default="utf-8-sig"):
    while True:
        raw = ask_text("请输入编码格式", default=default)
        try:
            codecs.lookup(raw)
            return raw
        except LookupError:
            print(ERROR_PREFIX + "不支持的编码格式，例如 utf-8、utf-8-sig、gbk。")


def parse_delimiter(raw):
    """解析分隔符：支持名称（comma/逗号等）或任意单个字符。"""
    key = raw.strip().lower()
    if key in DELIMITER_NAMES:
        return DELIMITER_NAMES[key]
    if raw.strip() in DELIMITER_NAMES:
        return DELIMITER_NAMES[raw.strip()]
    if len(raw.strip()) == 1:
        return raw.strip()
    raise ValueError("分隔符无效，请输入 comma/semicolon/space/tab 或单个字符。")


def parse_index_list(raw, total):
    parts = [p for p in re.split(r"[,，\s]+", raw.strip()) if p]
    if not parts:
        raise ValueError("请输入至少一个工作表编号。")
    indexes = []
    for part in parts:
        if not part.isdigit() or not 1 <= int(part) <= total:
            raise ValueError(f"编号 {part} 无效，请输入 1 到 {total} 之间的编号。")
        if int(part) not in indexes:
            indexes.append(int(part))
    return indexes


def choose_column(df, prompt="请输入字段编号", numeric=False):
    columns = [c for c in df.columns
               if not numeric or data_loader.infer_column_type(df[c]) == "numerical"]
    if not columns:
        print(ERROR_PREFIX + "没有符合条件的字段。")
        return None
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    idx = ask_int(prompt, 1, len(columns))
    return columns[idx - 1]


def show_result(result, rows=10):
    if isinstance(result, pd.DataFrame):
        print(result.head(rows).to_string(index=False))
        print(f"（共 {len(result)} 行，{len(result.columns)} 列）")
    elif isinstance(result, dict):
        print_dict(result)
    else:
        print(result)


def print_dict(data, indent=0):
    pad = " " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 2)
        elif isinstance(value, pd.DataFrame):
            print(f"{pad}{key}:")
            print(value.to_string(index=False))
        else:
            print(f"{pad}{key}: {value}")


def print_stats(column, stats):
    print(f"\n【字段：{column}】")
    if "mean" in stats:
        for key in ("mean", "median", "std", "range"):
            print(f"  {STAT_LABELS[key]}：{stats[key]:.4f}")
        q = stats["quartiles"]
        print(f"  25%分位数：{q['25%']:.4f}    75%分位数：{q['75%']:.4f}")
    else:
        print(f"  唯一值数量：{stats['unique_count']}    众数：{stats['mode']}")
        keys = list(stats["counts"].keys())
        table = pd.DataFrame({
            "取值": [str(k) for k in keys],
            "频数": [stats["counts"][k] for k in keys],
            "频率": [round(stats["frequencies"][k], 4) for k in keys],
        })
        print(table.to_string(index=False))


def run_menu(title, items):
    """通用子菜单：items 为 [(标签, 处理函数)]，输入 0 返回上一级。"""
    while True:
        print(f"\n---------- {title} ----------")
        for i, (label, _) in enumerate(items, 1):
            print(f"  {i}. {label}")
        print("  0. 返回上一级（输入 m 直接返回主菜单）")
        raw = ask("请选择功能编号：")
        if raw == "0":
            return
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            try:
                items[int(raw) - 1][1]()
            except (BackToMain, ExitProgram):
                raise
            except Exception as exc:
                print(ERROR_PREFIX + f"操作失败：{exc}")
        else:
            print(ERROR_PREFIX + "请输入菜单中的有效编号。")


def timestamp():
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


# ------------------------------------------------------------------ 应用主体

class App:
    """应用状态与功能菜单。"""

    def __init__(self):
        self.path = None
        self.sheets = {}
        self.active_sheet = None
        self.df = None
        self.preview_rows = 10
        self.export_decimals = None
        self.history = HistoryManager(os.path.join(OUTPUT_DIR, "history"))

    # ---- 通用
    def need_df(self):
        if self.df is None:
            print(ERROR_PREFIX + "尚未导入数据，请先执行【数据导入】。")
            return False
        return True

    def commit(self, result, action, summary):
        print("\n【处理结果预览】")
        show_result(result, self.preview_rows)
        self.history.add(action, result, summary)
        if ask_yes_no("是否用该结果替换当前工作数据"):
            self.df = result
            print("当前工作数据已更新。")
        else:
            print("未替换当前数据，结果已记录到历史记录中。")

    def ask_export_decimals(self):
        if not ask_yes_no("导出时是否应用格式化规则（浮点字段统一小数位）"):
            return None
        default = self.export_decimals if self.export_decimals is not None else 2
        return ask_int("请输入小数位数", 0, 10, default=default)

    # ---- 主菜单
    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        print("提示：在任意输入提示下输入 m 可返回主菜单，输入 q 可退出程序。")
        try:
            self.main_menu()
        except ExitProgram:
            pass
        print("程序已退出。")

    def main_menu(self):
        items = [
            ("数据导入", self.menu_import),
            ("数据格式操作", self.menu_format),
            ("数据内容清洗", self.menu_clean),
            ("统计分析", self.menu_stats),
            ("数据拆分与导出", self.menu_export),
            ("历史记录", self.menu_history),
        ]
        while True:
            try:
                print("\n==================== 主菜单 ====================")
                for i, (label, _) in enumerate(items, 1):
                    print(f"  {i}. {label}")
                print("  0. 退出程序")
                raw = ask("请选择功能编号：")
                if raw == "0":
                    raise ExitProgram()
                if raw.isdigit() and 1 <= int(raw) <= len(items):
                    try:
                        items[int(raw) - 1][1]()
                    except (BackToMain, ExitProgram):
                        raise
                    except Exception as exc:
                        print(ERROR_PREFIX + f"操作失败：{exc}")
                else:
                    print(ERROR_PREFIX + "请输入菜单中的有效编号。")
            except BackToMain:
                continue

    # ---- 数据导入
    def menu_import(self):
        run_menu("数据导入", [
            ("导入Excel文件（选择工作表）", self.import_file),
            ("切换活动工作表", self.select_sheet),
            ("查看数据元数据", self.show_metadata),
            ("预览数据", self.show_preview),
            ("设置预览行数", self.set_preview_rows),
        ])

    def import_file(self):
        path = ask_path("请输入Excel文件路径")
        try:
            names = data_loader.list_sheets(path)
        except data_loader.DataLoadError as exc:
            print(ERROR_PREFIX + str(exc))
            return
        print(f"检测到 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        mode = ask_choice("导入方式", {
            "1": "导入单个工作表",
            "2": "导入多个工作表（输入编号，用逗号分隔）",
            "3": "批量导入全部工作表",
        })
        if mode == "1":
            idx = ask_int("请输入工作表编号", 1, len(names))
            selected = [names[idx - 1]]
        elif mode == "2":
            selected = [names[i - 1] for i in parse_index_list(ask_text("请输入工作表编号（如 1,3）"), len(names))]
        else:
            selected = list(names)
        try:
            self.sheets = data_loader.load_sheets(path, selected)
        except data_loader.DataLoadError as exc:
            print(ERROR_PREFIX + str(exc))
            return
        self.path = path
        self.active_sheet = selected[0]
        self.df = self.sheets[self.active_sheet]
        print(f"成功导入 {len(selected)} 个工作表，当前活动工作表：{self.active_sheet}")

    def select_sheet(self):
        if not self.sheets:
            print(ERROR_PREFIX + "尚未导入任何工作表。")
            return
        names = list(self.sheets)
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        idx = ask_int("请输入工作表编号", 1, len(names))
        self.active_sheet = names[idx - 1]
        self.df = self.sheets[self.active_sheet]
        print(f"已切换到工作表：{self.active_sheet}")

    def show_metadata(self):
        if not self.need_df():
            return
        print(f"工作表：{self.active_sheet}    行数：{len(self.df)}    列数：{len(self.df.columns)}")
        print(data_loader.get_metadata(self.df).to_string(index=False))

    def show_preview(self):
        if not self.need_df():
            return
        print(data_loader.preview_data(self.df, self.preview_rows).to_string(index=False))

    def set_preview_rows(self):
        self.preview_rows = ask_int("请输入预览行数", 1, 1000, default=self.preview_rows)
        print(f"预览行数已设置为 {self.preview_rows}")

    # ---- 数据格式操作
    def menu_format(self):
        run_menu("数据格式操作", [
            ("行转列（宽表 / 合并）", self.op_rows_to_columns),
            ("列转行（按分隔符拆分）", self.op_columns_to_rows),
            ("枚举值替换（映射表）", self.op_enum_replace),
            ("数值格式化", self.op_number_format),
            ("日期标准化", self.op_date_format),
            ("字符串处理", self.op_string_process),
        ])

    def op_rows_to_columns(self):
        if not self.need_df():
            return
        df = self.df
        print("请选择聚合关键字段（作为行标识）：")
        key = choose_column(df)
        print("请选择需要转换的值字段：")
        value = choose_column(df)
        if key is None or value is None:
            return
        if key == value:
            print(ERROR_PREFIX + "键字段与值字段不能相同。")
            return
        mode = ask_choice("转换方式", {
            "1": "宽表：同一键的多个值横向展开为多列",
            "2": "合并：同一键的值用连接符拼接为一个字段",
        })
        prefix = ask_text("前缀文本（可留空）", default="", allow_empty=True)
        suffix = ask_text("后缀文本（可留空）", default="", allow_empty=True)
        connector = ","
        if mode == "2":
            connector = parse_delimiter(ask_text("连接符（comma/semicolon/space/tab 或单个字符）", default="comma"))
        result = data_processor.rows_to_columns(
            df, key, value, "wide" if mode == "1" else "join", connector, prefix, suffix)
        self.commit(result, "行转列", f"键={key}, 值={value}")

    def op_columns_to_rows(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择需要拆分的字段编号")
        if col is None:
            return
        choice = ask_choice("分隔符", {
            "1": "自动识别", "2": "逗号", "3": "分号", "4": "空格", "5": "Tab", "6": "自定义",
        })
        delimiter_map = {"1": "auto", "2": ",", "3": ";", "4": " ", "5": "\t"}
        if choice == "6":
            delimiter = parse_delimiter(ask_text("请输入自定义分隔符"))
        else:
            delimiter = delimiter_map[choice]
        quote_choice = ask_choice("文本标记", {"1": "不加标记", "2": "单引号", "3": "双引号"})
        quote = {"1": "none", "2": "single", "3": "double"}[quote_choice]
        result = data_processor.columns_to_rows(self.df, col, delimiter, quote)
        self.commit(result, "列转行", f"字段={col}, 分隔符={delimiter!r}")

    def op_enum_replace(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择需要替换的字段编号")
        if col is None:
            return
        path = ask_path("请输入映射表文件路径（第一行为表头，第一列原值，第二列新值）")
        mapping = data_processor.load_mapping_file(path)
        print(f"已加载映射规则 {len(mapping)} 条")
        result = data_processor.replace_enum_values(self.df, col, mapping)
        self.commit(result, "枚举值替换", f"字段={col}, 规则数={len(mapping)}")

    def op_number_format(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择数值字段编号", numeric=True)
        if col is None:
            return
        choice = ask_choice("格式化方式", {"1": "小数位保留", "2": "百分比", "3": "科学计数法"})
        mode = {"1": "decimal", "2": "percent", "3": "scientific"}[choice]
        decimals = ask_int("保留小数位数", 0, 10, default=2)
        result = data_processor.format_numeric(self.df, col, mode, decimals)
        if mode == "decimal":
            self.export_decimals = decimals
        self.commit(result, "数值格式化", f"字段={col}, 方式={mode}, 小数位={decimals}")

    def op_date_format(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择日期字段编号")
        if col is None:
            return
        choice = ask_choice("目标日期格式", {
            "1": "ISO 8601（2024-01-31）",
            "2": "斜杠格式（2024/01/31）",
            "3": "中文格式（2024年01月31日）",
            "4": "自定义格式（如 %d-%m-%Y）",
        })
        formats = {"1": "%Y-%m-%d", "2": "%Y/%m/%d", "3": "%Y年%m月%d日"}
        if choice in formats:
            fmt = formats[choice]
        else:
            fmt = ask_text("请输入自定义日期格式（strftime 格式）")
        result = data_processor.standardize_dates(self.df, col, fmt)
        self.commit(result, "日期标准化", f"字段={col}, 格式={fmt}")

    def op_string_process(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择文本字段编号")
        if col is None:
            return
        choice = ask_choice("字符串处理方式", {
            "1": "转大写", "2": "转小写", "3": "首字母大写",
            "4": "去除所有空格", "5": "去除首尾空格并合并中间空格", "6": "过滤特殊字符（保留中英文、数字、空格）",
        })
        modes = {"1": "upper", "2": "lower", "3": "title", "4": "remove_spaces", "5": "trim", "6": "filter_special"}
        result = data_processor.process_strings(self.df, col, modes[choice])
        self.commit(result, "字符串处理", f"字段={col}, 模式={modes[choice]}")

    # ---- 数据内容清洗
    def menu_clean(self):
        run_menu("数据内容清洗", [
            ("缺失值统计", self.op_missing_stats),
            ("缺失值处理（删除 / 填充）", self.op_missing_handle),
            ("异常值检测（IQR）", self.op_outlier_detect),
            ("异常值处理（标记 / 替换）", self.op_outlier_handle),
            ("Z-score 标准化", self.op_zscore),
        ])

    def op_missing_stats(self):
        if not self.need_df():
            return
        stats = analysis.missing_statistics(self.df)
        print("\n【整体摘要】")
        for key, value in stats["summary"].items():
            print(f"  {key}：{value}")
        print("\n【按字段统计】")
        print(stats["by_field"].to_string(index=False))
        print("\n【按记录统计（缺失字段数分布）】")
        print(stats["by_record"].to_string(index=False))

    def op_missing_handle(self):
        if not self.need_df():
            return
        choice = ask_choice("缺失值处理方式", {"1": "删除含缺失值的记录", "2": "填充缺失值"})
        if choice == "1":
            scope = ask_choice("删除范围", {"1": "所有字段", "2": "指定字段"})
            cols = None
            if scope == "2":
                col = choose_column(self.df, "请选择字段编号")
                if col is None:
                    return
                cols = [col]
            result = data_processor.delete_missing_rows(self.df, cols)
            self.commit(result, "删除缺失值记录", f"范围={'全部字段' if cols is None else cols[0]}")
        else:
            col = choose_column(self.df, "请选择需要填充的字段编号")
            if col is None:
                return
            method_choice = ask_choice("填充方式", {
                "1": "均值（仅数值字段）", "2": "中位数（仅数值字段）", "3": "众数", "4": "自定义值",
            })
            if method_choice == "4":
                method = ask_text("请输入自定义填充值")
            else:
                method = {"1": "mean", "2": "median", "3": "mode"}[method_choice]
            result = data_processor.handle_missing_values_fill(self.df, col, method)
            self.commit(result, "缺失值填充", f"字段={col}, 方式={method}")

    def op_outlier_detect(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择数值字段编号", numeric=True)
        if col is None:
            return
        series = analysis.to_numeric_series(self.df, col)
        lower, upper = analysis.iqr_bounds(series)
        outliers = analysis.detect_outliers_iqr(self.df, col)
        print(f"IQR 下界：{lower:.4f}    上界：{upper:.4f}")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(self.df):.2%}）")
        if not outliers.empty:
            print(outliers.head(self.preview_rows).to_string(index=False))
        self.history.add("异常值检测", outliers, f"字段={col}, 数量={len(outliers)}")
        print("检测结果已记录到历史记录。")

    def op_outlier_handle(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择数值字段编号", numeric=True)
        if col is None:
            return
        method_choice = ask_choice("异常值检测方法", {"1": "IQR（四分位距）", "2": "Z-score"})
        threshold = 3.0
        if method_choice == "2":
            threshold = ask_float("请输入Z-score阈值（大于0）", minimum=0.0, default=3.0)
            if threshold <= 0:
                print(ERROR_PREFIX + "Z-score阈值必须大于0。")
                return
        method = "iqr" if method_choice == "1" else "zscore"
        action_choice = ask_choice("异常值处理方式", {
            "1": "标记异常值（新增标记字段）",
            "2": "截断至边界值",
            "3": "替换为中位数",
            "4": "置为缺失值",
        })
        action = {"1": "mark", "2": "clip", "3": "median", "4": "missing"}[action_choice]
        result = data_processor.handle_outliers(self.df, col, method, action, threshold)
        self.commit(result, "异常值处理", f"字段={col}, 方法={method}, 处理={action}")

    def op_zscore(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择数值字段编号", numeric=True)
        if col is None:
            return
        new_col = ask_text("请输入标准化结果字段名", default=f"{col}_zscore")
        result = data_processor.zscore_normalize(self.df, col, new_col)
        self.commit(result, "Z-score标准化", f"字段={col}, 新字段={new_col}")

    # ---- 统计分析
    def menu_stats(self):
        run_menu("统计分析", [
            ("描述性统计", self.op_descriptive),
            ("数值字段频数分布（分箱）", self.op_frequency),
            ("字段相关系数", self.op_correlation),
        ])

    def op_descriptive(self):
        if not self.need_df():
            return
        scope = ask_choice("统计范围", {"1": "单个字段", "2": "全部字段"})
        if scope == "1":
            col = choose_column(self.df, "请选择字段编号")
            if col is None:
                return
            cols = [col]
        else:
            cols = list(self.df.columns)
        results = {}
        for col in cols:
            try:
                stats = analysis.get_descriptive_stats(self.df, col)
            except ValueError as exc:
                print(ERROR_PREFIX + f"字段 {col} 已跳过：{exc}")
                continue
            print_stats(col, stats)
            results[str(col)] = stats
        if results:
            self.history.add("描述性统计", results, f"字段数={len(results)}")
            print("\n统计结果已记录到历史记录。")

    def op_frequency(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择数值字段编号", numeric=True)
        if col is None:
            return
        bins = ask_int("请输入分组数量", 2, 100, default=10)
        method_choice = ask_choice("分箱方式", {"1": "等宽分箱", "2": "等频分箱"})
        method = "width" if method_choice == "1" else "frequency"
        table = analysis.frequency_distribution(self.df, col, bins, method)
        print(table.to_string(index=False))
        self.history.add("频数分布", table, f"字段={col}, 分组={bins}, 方式={method}")
        print("频数分布已记录到历史记录。")

    def op_correlation(self):
        if not self.need_df():
            return
        numeric_cols = [c for c in self.df.columns
                        if data_loader.infer_column_type(self.df[c]) == "numerical"]
        if len(numeric_cols) < 2:
            print(ERROR_PREFIX + "至少需要两个数值字段才能计算相关系数。")
            return
        method_choice = ask_choice("相关系数方法", {"1": "Pearson（线性相关）", "2": "Spearman（秩相关）"})
        method = "pearson" if method_choice == "1" else "spearman"
        matrix = analysis.correlation_matrix(self.df, numeric_cols, method)
        print(matrix.to_string())
        self.history.add("相关系数", matrix, f"方法={method}, 字段数={len(numeric_cols)}")
        print("相关系数矩阵已记录到历史记录。")

    # ---- 数据拆分与导出
    def menu_export(self):
        run_menu("数据拆分与导出", [
            ("按字段拆分并导出为 Excel（多工作表）", self.op_split_excel),
            ("批量导出 CSV", self.op_csv_export),
            ("导出当前数据为 Excel 单文件", self.op_export_excel),
        ])

    def op_split_excel(self):
        if not self.need_df():
            return
        col = choose_column(self.df, "请选择拆分字段编号")
        if col is None:
            return
        groups = exporter.split_by_column(self.df, col)
        print(f"按字段 {col} 拆分为 {len(groups)} 组：{', '.join(groups.keys())}")
        decimals = self.ask_export_decimals()
        path = ask_path("请输入导出文件路径", default=os.path.join(OUTPUT_DIR, f"split_{timestamp()}.xlsx"))
        name_map = exporter.export_split_excel(groups, path, decimals)
        for label, sheet in name_map.items():
            if label != sheet:
                print(f"  取值 '{label}' 的工作表名已修正为 '{sheet}'")
        print(f"导出成功：{path}")

    def op_csv_export(self):
        if not self.need_df():
            return
        mode = ask_choice("导出方式", {"1": "整表导出为单个 CSV 文件", "2": "按字段拆分批量导出多个 CSV 文件"})
        delimiter = parse_delimiter(ask_text("请输入分隔符（comma/semicolon/space/tab 或单个字符）", default="comma"))
        encoding = ask_encoding()
        decimals = self.ask_export_decimals()
        if mode == "1":
            path = ask_path("请输入输出文件路径", default=os.path.join(OUTPUT_DIR, f"data_{timestamp()}.csv"))
            exporter.export_csv(self.df, path, delimiter, encoding, decimals)
            print(f"导出成功：{path}")
        else:
            col = choose_column(self.df, "请选择拆分字段编号")
            if col is None:
                return
            groups = exporter.split_by_column(self.df, col)
            directory = ask_path("请输入输出目录", default=os.path.join(OUTPUT_DIR, f"csv_{timestamp()}"))
            files = exporter.export_split_csv(groups, directory, delimiter, encoding, decimals)
            print(f"批量导出成功，共 {len(files)} 个文件：")
            for f in files:
                print(f"  {f}")

    def op_export_excel(self):
        if not self.need_df():
            return
        decimals = self.ask_export_decimals()
        path = ask_path("请输入导出文件路径", default=os.path.join(OUTPUT_DIR, f"data_{timestamp()}.xlsx"))
        exporter.export_excel(self.df, path, decimals)
        print(f"导出成功：{path}")

    # ---- 历史记录
    def menu_history(self):
        run_menu("历史记录", [
            ("查看历史记录列表", self.history_list),
            ("查看某条历史结果", self.history_view),
            ("保存某条历史结果到文件", self.history_save),
            ("从文件加载历史结果", self.history_load),
        ])

    def history_list(self):
        records = self.history.list_records()
        if not records:
            print("暂无历史记录。")
            return
        print(pd.DataFrame(records).to_string(index=False))

    def history_view(self):
        if len(self.history) == 0:
            print("暂无历史记录。")
            return
        idx = ask_int("请输入记录编号", 1, len(self.history))
        record = self.history.get(idx)
        print(f"\n【记录 {idx}】{record['时间']}  操作：{record['操作']}  摘要：{record['摘要']}")
        show_result(record["结果"], self.preview_rows)

    def history_save(self):
        if len(self.history) == 0:
            print("暂无历史记录。")
            return
        idx = ask_int("请输入要保存的记录编号", 1, len(self.history))
        path = ask_path("请输入保存路径", default=os.path.join(OUTPUT_DIR, "history", f"record_{idx}.pkl"))
        self.history.save_record(idx, path)
        print(f"历史记录已保存：{path}")

    def history_load(self):
        path = ask_path("请输入历史记录文件路径")
        record = self.history.load_record(path)
        print(f"已加载历史记录，新编号：{record['编号']}，操作：{record['操作']}")
