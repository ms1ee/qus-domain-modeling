"""交互式命令行界面：主菜单、子菜单导航与各功能的操作流程。"""

from datetime import datetime

import pandas as pd

import analysis
import data_processor as dp
import excel_io
import splitter
from history import OperationHistory
from models import FormattingRule, TransformationConfig
from validators import (
    ask_choice,
    ask_column,
    ask_file_path,
    ask_float,
    ask_int,
    ask_text,
    ask_yes_no,
)

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
    ("0", "退出程序"),
]
LETTER_JUMP = {"a": "1", "b": "2", "c": "3", "d": "4", "e": "5", "f": "6"}
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
DATE_FORMAT_CHOICES = {"iso": "ISO 8601 格式 YYYY-MM-DD", "custom": "自定义格式"}
NUMBER_FORMAT_CHOICES = {"fixed": "小数", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODE_CHOICES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "remove_spaces": "去除空格",
    "remove_special": "过滤特殊字符",
}
DELIMITER_CHOICES = {"auto": "自动识别", "comma": "逗号", "semicolon": "分号", "space": "空格", "tab": "制表符"}
MARK_CHOICES = {"none": "不标记", "single": "单引号", "double": "双引号"}
OUTLIER_MODE_CHOICES = {
    "mark": "仅标记",
    "clip": "替换为边界值",
    "missing": "替换为缺失值",
    "remove": "删除异常记录",
}
DEFAULT_OUTPUT_DIR = "output"


def _print_df(df):
    print(df.to_string(index=False))


def _resolve_columns(df, raw, numeric=False):
    """解析逗号分隔的字段列表（名称或序号），返回字段列表。"""
    names = {str(c): c for c in df.columns}
    result = []
    tokens = [t.strip() for t in raw.split(",") if t.strip()]
    for token in tokens:
        if token in names:
            col = names[token]
        elif token.isdigit() and 1 <= int(token) <= len(df.columns):
            col = df.columns[int(token) - 1]
        else:
            raise ValueError(f"字段 '{token}' 不存在。")
        if numeric and not analysis.is_numeric_column(df[col]):
            raise ValueError(f"字段 '{token}' 不是数值型字段。")
        if col not in result:
            result.append(col)
    if not result:
        raise ValueError("未选择任何字段。")
    return result


def _ask_encoding():
    while True:
        raw = ask_text("请输入编码（默认 utf-8，可选 utf-8-sig、gbk 等）: ", allow_empty=True) or "utf-8"
        try:
            return excel_io.validate_encoding(raw)
        except ValueError as exc:
            print(f"{exc}，请重新输入。")


def _ask_csv_delimiter():
    while True:
        raw = input("请输入分隔符（默认逗号，输入 \\t 表示制表符）: ").strip()
        if raw == "":
            return ","
        if raw in ("\\t", "tab"):
            return "\t"
        if len(raw) == 1:
            return raw
        print("分隔符只能为单个字符，请重新输入。")


def _ask_output_dir():
    return ask_text(f"输出目录（默认 {DEFAULT_OUTPUT_DIR}）: ", allow_empty=True) or DEFAULT_OUTPUT_DIR


def _ask_date_format():
    choice = ask_choice("日期格式 [iso(ISO 8601)/custom(自定义)]（默认 iso）: ", DATE_FORMAT_CHOICES, default="iso")
    if choice == "iso":
        return "iso"
    while True:
        fmt = ask_text("请输入自定义日期格式（如 %Y/%m/%d）: ")
        try:
            dp.validate_date_format(fmt)
            return fmt
        except ValueError as exc:
            print(f"{exc}，请重新输入。")


class App:
    """命令行应用主控制器，维护工作表数据、历史记录与格式化规则。"""

    def __init__(self):
        self.file_path = None
        self.sheets = {}
        self.current_sheet = None
        self.preview_rows = 10
        self.history = OperationHistory()
        self.formatting_rule = FormattingRule()
        self.handlers = {
            "1": self._menu_import,
            "2": self._menu_format,
            "3": self._menu_clean,
            "4": self._menu_stats,
            "5": self._menu_split,
            "6": self._menu_history,
        }

    # ------------------------------------------------------------------
    # 基础状态与导航
    # ------------------------------------------------------------------

    @property
    def df(self):
        if self.current_sheet is None:
            return None
        return self.sheets.get(self.current_sheet)

    def _require_data(self):
        if self.df is None:
            print("当前没有可用数据，请先通过【数据导入】导入工作表。")
            return False
        return True

    def _set_result(self, base_name, df, operation, summary):
        name = base_name
        index = 1
        while name in self.sheets:
            name = f"{base_name}_{index}"
            index += 1
        self.sheets[name] = df
        self.current_sheet = name
        self.history.add(operation, summary, df)
        print(f"结果已保存为当前工作表【{name}】，共 {len(df)} 行、{len(df.columns)} 列。")

    def _ask_main_menu(self):
        print("\n========== 主菜单 ==========")
        for key, label in MAIN_MENU_ITEMS:
            print(f"  {key}. {label}")
        print("  提示：可输入 a-f 直接切换到对应功能（a=数据导入 ... f=操作历史）")
        valid = {k for k, _ in MAIN_MENU_ITEMS}
        while True:
            raw = input("请选择功能编号: ").strip().lower()
            if raw in LETTER_JUMP:
                return LETTER_JUMP[raw]
            if raw in valid:
                return raw
            print("无效选择，请输入菜单中的编号。")

    def _ask_submenu(self, title, options):
        """显示子菜单。返回 (kind, value)：kind 为 option / menu / jump。"""
        print(f"\n========== {title} ==========")
        for key, label in options:
            print(f"  {key}. {label}")
        print("  m. 返回主菜单")
        print("  a-f. 直接切换功能（a数据导入 b数据格式操作 c数据内容清洗 d统计分析 e数据拆分与导出 f操作历史）")
        valid = {k for k, _ in options}
        while True:
            raw = input("请输入命令: ").strip().lower()
            if raw in valid:
                return "option", raw
            if raw == "m":
                return "menu", None
            if raw in LETTER_JUMP:
                return "jump", LETTER_JUMP[raw]
            print("无效命令，请重新输入。")

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        pending = None
        while True:
            if pending is None:
                choice = self._ask_main_menu()
            else:
                choice = pending
                pending = None
            if choice == "0":
                print("感谢使用，再见！")
                return
            handler = self.handlers.get(choice)
            if handler is None:
                print("无效选择。")
                continue
            try:
                result = handler()
            except Exception as exc:  # 保证单次操作失败不会终止程序
                print(f"操作失败：{exc}")
                result = None
            if result in self.handlers:
                pending = result

    # ------------------------------------------------------------------
    # 1. 数据导入
    # ------------------------------------------------------------------

    def _menu_import(self):
        options = [
            ("1", "导入Excel文件（选择工作表）"),
            ("2", "切换当前工作表"),
            ("3", "查看数据元信息"),
            ("4", "数据预览"),
            ("5", "批量导入全部工作表"),
            ("6", "设置预览行数"),
        ]
        while True:
            kind, value = self._ask_submenu("数据导入", options)
            if kind == "menu":
                return None
            if kind == "jump":
                return value
            if value == "1":
                self._import_workbook(batch=False)
            elif value == "2":
                self._switch_sheet()
            elif value == "3":
                self._show_metadata()
            elif value == "4":
                self._preview()
            elif value == "5":
                self._import_workbook(batch=True)
            elif value == "6":
                self.preview_rows = ask_int(
                    f"请输入预览行数（当前 {self.preview_rows}，回车保持不变）: ",
                    default=self.preview_rows, min_value=1, max_value=1000,
                )
                print(f"预览行数已设置为 {self.preview_rows}。")

    def _ask_sheet_selection(self, names):
        print("请输入要导入的工作表序号或名称，多个用逗号分隔，直接回车选择第一个工作表。")
        while True:
            raw = input("工作表选择: ").strip()
            if raw == "":
                return [names[0]]
            chosen = []
            ok = True
            for token in [t.strip() for t in raw.split(",") if t.strip()]:
                if token in names:
                    name = token
                elif token.isdigit() and 1 <= int(token) <= len(names):
                    name = names[int(token) - 1]
                else:
                    print(f"工作表 '{token}' 不存在，请重新输入。")
                    ok = False
                    break
                if name not in chosen:
                    chosen.append(name)
            if ok and chosen:
                return chosen

    def _import_workbook(self, batch=False):
        path = ask_file_path("请输入Excel文件路径(.xlsx/.xls): ", extensions=excel_io.SUPPORTED_EXTENSIONS)
        try:
            names = excel_io.list_worksheets(path)
        except ValueError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"该文件共包含 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        selected = list(names) if batch else self._ask_sheet_selection(names)
        try:
            loaded = excel_io.load_worksheets(path, selected)
        except ValueError as exc:
            print(f"导入失败：{exc}")
            return
        self.file_path = path
        self.sheets = loaded
        self.current_sheet = selected[0]
        for name, df in loaded.items():
            print(f"  已导入工作表【{name}】：{len(df)} 行，{len(df.columns)} 列")
        print(f"当前工作表：{self.current_sheet}")
        self.history.add("数据导入", f"导入 {os.path.basename(path)} 的 {len(selected)} 个工作表")

    def _switch_sheet(self):
        if not self.sheets:
            print("尚未导入任何工作表。")
            return
        names = list(self.sheets.keys())
        for i, name in enumerate(names, 1):
            marker = " (当前)" if name == self.current_sheet else ""
            print(f"  {i}. {name}{marker}")
        while True:
            raw = input("请输入要切换的工作表序号或名称: ").strip()
            if raw in self.sheets:
                self.current_sheet = raw
                break
            if raw.isdigit() and 1 <= int(raw) <= len(names):
                self.current_sheet = names[int(raw) - 1]
                break
            print("工作表不存在，请重新输入。")
        print(f"当前工作表已切换为【{self.current_sheet}】。")

    def _show_metadata(self):
        if not self._require_data():
            return
        df = self.df
        print(f"工作表：{self.current_sheet}，行数：{len(df)}，列数：{len(df.columns)}")
        rows = []
        for i, meta in enumerate(excel_io.get_field_metadata(df), 1):
            rows.append({
                "序号": i,
                "字段名": meta["name"],
                "数据类型": DATA_TYPE_LABELS.get(meta["dataType"], meta["dataType"]),
                "缺失比例": f"{meta['missingValueProportion'] * 100:.2f}%",
            })
        _print_df(pd.DataFrame(rows))

    def _preview(self):
        if not self._require_data():
            return
        n = ask_int(f"请输入预览行数（回车默认 {self.preview_rows}）: ",
                    default=self.preview_rows, min_value=1, max_value=100000)
        _print_df(excel_io.preview_data(self.df, n))

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------

    def _menu_format(self):
        options = [
            ("1", "行转列（聚合键与取值字段）"),
            ("2", "列转行（逐行模式，分隔符拆分）"),
            ("3", "枚举值映射替换"),
            ("4", "数值格式化"),
            ("5", "日期标准化"),
            ("6", "字符串处理"),
            ("7", "配置格式化规则"),
            ("8", "应用当前格式化规则"),
        ]
        while True:
            kind, value = self._ask_submenu("数据格式操作", options)
            if kind == "menu":
                return None
            if kind == "jump":
                return value
            if not self._require_data():
                continue
            if value == "1":
                self._row_to_column_flow()
            elif value == "2":
                self._column_to_row_flow()
            elif value == "3":
                self._mapping_flow()
            elif value == "4":
                self._number_format_flow()
            elif value == "5":
                self._date_flow()
            elif value == "6":
                self._string_flow()
            elif value == "7":
                self._configure_rule_flow()
            elif value == "8":
                self._apply_rule_flow()

    def _row_to_column_flow(self):
        df = self.df
        key = ask_column(df, "请选择聚合键字段（名称或序号）: ")
        value = ask_column(df, "请选择取值字段（名称或序号）: ")
        if key == value:
            print("聚合键字段与取值字段不能相同。")
            return
        connector = ask_text("中间连接符（默认 _，回车使用默认值）: ", allow_empty=True) or "_"
        prefix = ask_text("前缀文本（可为空）: ", allow_empty=True)
        suffix = ask_text("后缀文本（可为空）: ", allow_empty=True)
        result = dp.row_to_column(df, key, value, connector, prefix, suffix)
        self._set_result("行转列结果", result, "行列转换-行转列",
                         f"聚合键 {key}，取值字段 {value}，结果 {len(result)} 行")

    def _column_to_row_flow(self):
        df = self.df
        column = ask_column(df, "请选择需要拆分的字段（名称或序号）: ")
        delimiter = ask_choice("分隔符 [auto(自动识别)/comma(逗号)/semicolon(分号)/space(空格)/tab(制表符)]（默认 auto）: ",
                               DELIMITER_CHOICES, default="auto")
        connector = ask_text("中间连接符（默认 \", \"，回车使用默认值）: ", allow_empty=True) or ", "
        prefix = ask_text("前缀文本（可为空）: ", allow_empty=True)
        suffix = ask_text("后缀文本（可为空）: ", allow_empty=True)
        mark = ask_choice("文本标记 [none(不标记)/single(单引号)/double(双引号)]（默认 none）: ",
                          MARK_CHOICES, default="none")
        config = TransformationConfig(
            mode="column_to_row", delimiter=delimiter, connector=connector,
            prefix=prefix, suffix=suffix, text_marking_mode=mark,
        )
        result = dp.column_to_row(df, column, config)
        self._set_result("列转行结果", result, "行列转换-列转行",
                         f"字段 {column}，分隔符 {delimiter}，标记 {mark}")

    def _mapping_flow(self):
        df = self.df
        column = ask_column(df, "请选择需要替换枚举值的字段（名称或序号）: ")
        path = ask_file_path("请输入映射表路径(.csv/.xlsx，第一列原值，第二列新值): ",
                             extensions=(".csv", ".xlsx", ".xls"))
        mapping = dp.load_mapping_table(path)
        result = dp.apply_value_mapping(df, column, mapping)
        self._set_result("映射结果", result, "数据格式-枚举映射",
                         f"字段 {column}，映射条目 {len(mapping)} 条")

    def _number_format_flow(self):
        df = self.df
        column = ask_column(df, "请选择数值字段（名称或序号）: ", numeric=True)
        places = ask_int("小数位数 0-10（默认 2）: ", default=2, min_value=0, max_value=10)
        mode = ask_choice("格式类型 [fixed(小数)/percent(百分比)/scientific(科学计数法)]（默认 fixed）: ",
                          NUMBER_FORMAT_CHOICES, default="fixed")
        result = dp.format_numeric(df, column, places, mode)
        self._set_result("数值格式化结果", result, "数据格式-数值格式化",
                         f"字段 {column}，{places} 位小数，类型 {mode}")

    def _date_flow(self):
        df = self.df
        column = ask_column(df, "请选择日期字段（名称或序号）: ")
        fmt = _ask_date_format()
        result = dp.standardize_dates(df, column, fmt)
        self._set_result("日期标准化结果", result, "数据格式-日期标准化",
                         f"字段 {column}，格式 {fmt}")

    def _string_flow(self):
        df = self.df
        column = ask_column(df, "请选择字符串字段（名称或序号）: ")
        mode = ask_choice("处理方式 [upper(转大写)/lower(转小写)/title(首字母大写)/remove_spaces(去空格)/remove_special(过滤特殊字符)]: ",
                          STRING_MODE_CHOICES)
        result = dp.process_strings(df, column, mode)
        self._set_result("字符串处理结果", result, "数据格式-字符串处理",
                         f"字段 {column}，方式 {mode}")

    def _configure_rule_flow(self):
        rule = self.formatting_rule
        places = ask_int(f"小数位数 0-10（当前 {rule.decimal_places}，回车保持）: ",
                         default=rule.decimal_places, min_value=0, max_value=10)
        number_format = ask_choice(
            f"数值格式 [fixed/percent/scientific]（当前 {rule.number_format}，回车保持）: ",
            NUMBER_FORMAT_CHOICES, default=rule.number_format)
        date_format = _ask_date_format()
        string_mode = ask_choice(
            "字符串处理 [none(不处理)/upper/lower/title/remove_spaces/remove_special]（默认 none）: ",
            {"none": "不处理", **STRING_MODE_CHOICES}, default="none")
        mapping = {}
        mapping_file = ""
        if ask_yes_no("是否配置枚举值映射表？", default=False):
            mapping_file = ask_file_path("请输入映射表路径(.csv/.xlsx): ", extensions=(".csv", ".xlsx", ".xls"))
            mapping = dp.load_mapping_table(mapping_file)
        self.formatting_rule = FormattingRule(
            decimal_places=places,
            number_format=number_format,
            date_format=date_format,
            string_processing_mode=string_mode,
            mapping=mapping,
            mapping_file=mapping_file,
        )
        print("格式化规则已更新。")

    def _apply_rule_flow(self):
        result = dp.apply_formatting_rule(self.df, self.formatting_rule)
        self._set_result("格式化结果", result, "数据格式-应用格式化规则", "按当前格式化规则处理全部字段")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------

    def _menu_clean(self):
        options = [
            ("1", "缺失值统计（字段与记录维度）"),
            ("2", "删除缺失值"),
            ("3", "缺失值填充（均值/中位数/众数/自定义）"),
            ("4", "IQR 异常值检测"),
            ("5", "异常值处理（标记/替换/删除）"),
            ("6", "Z-score 标准化"),
        ]
        while True:
            kind, value = self._ask_submenu("数据内容清洗", options)
            if kind == "menu":
                return None
            if kind == "jump":
                return value
            if not self._require_data():
                continue
            if value == "1":
                self._missing_stats()
            elif value == "2":
                self._delete_missing_flow()
            elif value == "3":
                self._fill_missing_flow()
            elif value == "4":
                self._iqr_flow()
            elif value == "5":
                self._outlier_handle_flow()
            elif value == "6":
                self._zscore_flow()

    def _missing_stats(self):
        summary = dp.missing_value_summary(self.df)
        print(f"总行数：{summary['total_rows']}，存在缺失的记录数：{summary['missing_records']}"
              f"（{summary['missing_record_ratio'] * 100:.2f}%），缺失单元格总数：{summary['total_missing_cells']}")
        fields = summary["fields"].copy()
        fields["缺失比例"] = fields["缺失比例"].map(lambda v: f"{v * 100:.2f}%")
        _print_df(fields)
        self.history.add("数据清洗-缺失值统计",
                         f"记录缺失 {summary['missing_records']} 条，缺失单元格 {summary['total_missing_cells']} 个",
                         summary["fields"])

    def _delete_missing_flow(self):
        df = self.df
        if ask_yes_no("是否仅针对单个字段删除缺失记录？（否则删除任一字段缺失的记录）", default=False):
            column = ask_column(df, "请选择字段（名称或序号）: ")
            result = dp.delete_missing_values(df, column)
        else:
            column = None
            result = dp.delete_missing_values(df)
        removed = len(df) - len(result)
        self._set_result("删除缺失值结果", result, "数据清洗-删除缺失值",
                         f"{'字段 ' + str(column) if column is not None else '全部字段'}，删除 {removed} 行")

    def _fill_missing_flow(self):
        df = self.df
        column = ask_column(df, "请选择需要填充的字段（名称或序号）: ")
        method = ask_choice("填充方式 [mean(均值)/median(中位数)/mode(众数)/custom(自定义值)]: ",
                            {"mean": "均值", "median": "中位数", "mode": "众数", "custom": "自定义值"})
        if method == "custom":
            value = ask_text("请输入自定义填充值: ")
            method_text = f"custom:{value}"
        else:
            method_text = method
        result = dp.handle_missing_values_fill(df, column, method_text)
        self._set_result("缺失值填充结果", result, "数据清洗-缺失值填充",
                         f"字段 {column}，方式 {method_text}")

    def _iqr_flow(self):
        df = self.df
        column = ask_column(df, "请选择数值字段（名称或序号）: ", numeric=True)
        lower, upper = analysis.get_outlier_bounds(df, column)
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"IQR 异常值边界：下界 {lower:.4f}，上界 {upper:.4f}")
        print(f"检测到异常值 {len(outliers)} 条（占比 {len(outliers) / len(df) * 100:.2f}%）")
        if len(outliers):
            print("异常值记录（最多显示前 20 条）：")
            _print_df(outliers.head(20))
        self.history.add("数据清洗-IQR异常值检测",
                         f"字段 {column}，边界 [{lower:.4f}, {upper:.4f}]，异常值 {len(outliers)} 条",
                         outliers)

    def _outlier_handle_flow(self):
        df = self.df
        column = ask_column(df, "请选择数值字段（名称或序号）: ", numeric=True)
        mode = ask_choice("处理方式 [mark(仅标记)/clip(替换为边界值)/missing(替换为缺失值)/remove(删除)]: ",
                          OUTLIER_MODE_CHOICES)
        result = dp.handle_outliers(df, column, mode)
        self._set_result("异常值处理结果", result, "数据清洗-异常值处理",
                         f"字段 {column}，方式 {mode}")

    def _zscore_flow(self):
        df = self.df
        column = ask_column(df, "请选择数值字段（名称或序号）: ", numeric=True)
        threshold = ask_float("请输入 Z-score 阈值（如 3）: ", min_value=1e-9)
        result = dp.zscore_normalize(df, column, threshold)
        flagged = int(result[f"{column}_zscore异常"].sum())
        print(f"Z-score 标准化完成，|z| > {threshold} 的记录共 {flagged} 条。")
        self._set_result("Z-score标准化结果", result, "数据清洗-Z-score标准化",
                         f"字段 {column}，阈值 {threshold}，异常 {flagged} 条")

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------

    def _menu_stats(self):
        options = [
            ("1", "描述性统计"),
            ("2", "频数分布（等宽/等频分箱）"),
            ("3", "相关系数（Pearson/Spearman）"),
        ]
        while True:
            kind, value = self._ask_submenu("统计分析", options)
            if kind == "menu":
                return None
            if kind == "jump":
                return value
            if not self._require_data():
                continue
            if value == "1":
                self._descriptive_flow()
            elif value == "2":
                self._frequency_flow()
            elif value == "3":
                self._correlation_flow()

    def _descriptive_flow(self):
        df = self.df
        column = ask_column(df, "请选择字段（名称或序号）: ")
        stats = analysis.get_descriptive_stats(df, column)
        if "mean" in stats:
            frame = pd.DataFrame([
                {"指标": "均值", "数值": stats["mean"]},
                {"指标": "中位数", "数值": stats["median"]},
                {"指标": "标准差", "数值": stats["std"]},
                {"指标": "极差", "数值": stats["range"]},
                {"指标": "25%分位数(Q1)", "数值": stats["quartiles"]["25%"]},
                {"指标": "75%分位数(Q3)", "数值": stats["quartiles"]["75%"]},
            ])
            _print_df(frame.round(4))
            summary = f"字段 {column}，均值 {stats['mean']:.4f}，中位数 {stats['median']:.4f}"
            self.history.add("统计分析-描述性统计", summary, frame)
        else:
            frame = pd.DataFrame([
                {"取值": k, "频数": stats["counts"][k], "频率": f"{stats['frequencies'][k] * 100:.2f}%"}
                for k in stats["counts"]
            ])
            _print_df(frame)
            print(f"众数：{stats['mode']}，唯一值个数：{stats['unique_count']}")
            summary = f"字段 {column}，众数 {stats['mode']}，唯一值 {stats['unique_count']} 个"
            self.history.add("统计分析-描述性统计", summary, frame)

    def _frequency_flow(self):
        df = self.df
        column = ask_column(df, "请选择数值字段（名称或序号）: ", numeric=True)
        method = ask_choice("分箱方式 [width(等宽)/frequency(等频)]（默认 width）: ",
                            {"width": "等宽", "frequency": "等频"}, default="width")
        bins = ask_int("分箱数量 2-100（默认 10）: ", default=10, min_value=2, max_value=100)
        table = analysis.frequency_distribution(df, column, method, bins)
        display = table.copy()
        display["频率"] = display["频率"].map(lambda v: f"{v * 100:.2f}%")
        _print_df(display.round(4) if False else display)
        self.history.add("统计分析-频数分布", f"字段 {column}，{method}分箱 {len(table)} 组", table)

    def _correlation_flow(self):
        df = self.df
        method = ask_choice("相关系数方法 [pearson/spearman]（默认 pearson）: ",
                            {"pearson": "Pearson", "spearman": "Spearman"}, default="pearson")
        raw = ask_text("请输入参与计算的数值字段（逗号分隔，回车表示全部数值字段）: ", allow_empty=True)
        columns = _resolve_columns(df, raw, numeric=True) if raw else None
        matrix = analysis.correlation_matrix(df, columns, method)
        _print_df(matrix.round(4).reset_index().rename(columns={"index": "字段"}))
        self.history.add("统计分析-相关系数", f"方法 {method}，字段数 {len(matrix.columns)}", matrix.reset_index())

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------

    def _menu_split(self):
        options = [
            ("1", "按分类字段拆分并导出 Excel（每个取值一个文件，工作表名为取值）"),
            ("2", "按分类字段拆分并批量导出 CSV"),
            ("3", "导出当前数据为 CSV"),
            ("4", "导出当前数据为 Excel"),
        ]
        while True:
            kind, value = self._ask_submenu("数据拆分与导出", options)
            if kind == "menu":
                return None
            if kind == "jump":
                return value
            if not self._require_data():
                continue
            if value == "1":
                self._split_excel_flow()
            elif value == "2":
                self._split_csv_flow()
            elif value == "3":
                self._export_csv_flow()
            elif value == "4":
                self._export_excel_flow()

    def _formatter_if_requested(self):
        if ask_yes_no("导出前是否应用当前格式化规则？", default=False):
            rule = self.formatting_rule
            return lambda data: dp.apply_formatting_rule(data, rule)
        return None

    def _split_excel_flow(self):
        df = self.df
        field = ask_column(df, "请选择分类字段（名称或序号）: ")
        groups = splitter.split_by_field(df, field)
        self._print_groups(groups)
        formatter = self._formatter_if_requested()
        output_dir = _ask_output_dir()
        base = ask_text(f"输出文件名前缀（回车使用 {self.current_sheet}）: ", allow_empty=True) or self.current_sheet
        created = splitter.export_split_excel(groups, output_dir, base, formatter)
        for path, sheet in created:
            print(f"  已导出：{path}（工作表：{sheet}）")
        self.history.add("数据拆分与导出", f"按 {field} 拆分为 {len(groups)} 组，导出 {len(created)} 个 Excel 文件")

    def _split_csv_flow(self):
        df = self.df
        field = ask_column(df, "请选择分类字段（名称或序号）: ")
        groups = splitter.split_by_field(df, field)
        self._print_groups(groups)
        delimiter = _ask_csv_delimiter()
        encoding = _ask_encoding()
        formatter = self._formatter_if_requested()
        output_dir = _ask_output_dir()
        base = ask_text(f"输出文件名前缀（回车使用 {self.current_sheet}）: ", allow_empty=True) or self.current_sheet
        created = splitter.export_split_csv(groups, output_dir, base, delimiter, encoding, formatter)
        for path in created:
            print(f"  已导出：{path}")
        self.history.add("数据拆分与导出", f"按 {field} 拆分为 {len(groups)} 组，导出 {len(created)} 个 CSV 文件")

    def _print_groups(self, groups):
        print(f"拆分结果共 {len(groups)} 组：")
        for key, group in groups.items():
            print(f"  {key}: {len(group)} 行")

    def _export_csv_flow(self):
        df = self.df
        delimiter = _ask_csv_delimiter()
        encoding = _ask_encoding()
        formatter = self._formatter_if_requested()
        output_dir = _ask_output_dir()
        name = ask_text(f"文件名（回车使用 {self.current_sheet}）: ", allow_empty=True) or self.current_sheet
        data = formatter(df) if formatter else df
        path = excel_io.export_csv(data, _join_path(output_dir, name, ".csv"), delimiter, encoding)
        print(f"已导出：{path}")
        self.history.add("数据导出", f"导出 CSV：{path}（{len(data)} 行）")

    def _export_excel_flow(self):
        df = self.df
        formatter = self._formatter_if_requested()
        output_dir = _ask_output_dir()
        name = ask_text(f"文件名（回车使用 {self.current_sheet}）: ", allow_empty=True) or self.current_sheet
        data = formatter(df) if formatter else df
        path = excel_io.export_excel({self.current_sheet: data}, _join_path(output_dir, name, ".xlsx"))
        print(f"已导出：{path}")
        self.history.add("数据导出", f"导出 Excel：{path}（{len(data)} 行）")

    # ------------------------------------------------------------------
    # 6. 操作历史
    # ------------------------------------------------------------------

    def _menu_history(self):
        options = [
            ("1", "查看历史记录"),
            ("2", "保存历史记录（JSON）"),
            ("3", "加载历史记录（JSON）"),
            ("4", "查看某条记录的结果数据"),
            ("5", "保存某条记录的结果数据（CSV）"),
        ]
        while True:
            kind, value = self._ask_submenu("操作历史", options)
            if kind == "menu":
                return None
            if kind == "jump":
                return value
            if value == "1":
                self._show_history()
            elif value == "2":
                self._save_history()
            elif value == "3":
                self._load_history()
            elif value == "4":
                self._view_history_result()
            elif value == "5":
                self._save_history_result()

    def _show_history(self):
        if len(self.history) == 0:
            print("暂无操作历史记录。")
            return
        for line in self.history.format_lines():
            print(line)

    def _ask_entry_index(self):
        if len(self.history) == 0:
            print("暂无操作历史记录。")
            return None
        self._show_history()
        number = ask_int("请输入历史记录序号: ", min_value=1, max_value=len(self.history))
        return number - 1

    def _save_history(self):
        default = f"history/history_{datetime.now():%Y%m%d_%H%M%S}.json"
        raw = ask_text(f"保存路径（回车默认 {default}）: ", allow_empty=True) or default
        if not raw.lower().endswith(".json"):
            raw += ".json"
        path = self.history.save(raw)
        print(f"历史记录已保存至：{path}")

    def _load_history(self):
        path = ask_file_path("请输入历史记录 JSON 文件路径: ", extensions=(".json",))
        count = self.history.load(path)
        print(f"已加载 {count} 条历史记录（结果数据不随历史文件恢复）。")

    def _view_history_result(self):
        index = self._ask_entry_index()
        if index is None:
            return
        result = self.history.get_result(index)
        if result is None:
            print("该记录没有结果数据。")
            return
        _print_df(result.head(self.preview_rows))

    def _save_history_result(self):
        index = self._ask_entry_index()
        if index is None:
            return
        path = ask_text("请输入保存路径(.csv): ")
        if not path.lower().endswith(".csv"):
            path += ".csv"
        delimiter = _ask_csv_delimiter()
        encoding = _ask_encoding()
        saved = self.history.save_result(index, path, delimiter, encoding)
        print(f"结果已保存至：{saved}")


def _join_path(directory, name, extension):
    import os

    filename = name if name.lower().endswith(extension) else f"{name}{extension}"
    return os.path.join(directory, filename)


def run_app():
    """启动命令行应用。"""
    app = App()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
