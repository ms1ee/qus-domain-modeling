"""命令行交互界面：菜单导航、各功能工作流与会话状态管理。"""
import pandas as pd

from analysis import (
    DATE,
    NUMERICAL,
    TEXT,
    classify_field,
    correlation_analysis,
    detect_outliers_iqr,
    detect_outliers_zscore,
    frequency_distribution,
    get_descriptive_stats,
    iqr_bounds,
    is_numeric_field,
)
from data_io import build_data_file, list_worksheets, load_worksheets, parse_metadata, validate_file_path
from data_processor import (
    apply_formatting_rules,
    column_to_row,
    delete_missing_rows,
    handle_missing_values_fill,
    handle_outliers,
    row_to_column,
    zscore_transform,
)
from exporter import (
    build_split_sheets,
    export_sheets_csv,
    export_split_excel,
    split_by_field,
    validate_encoding,
)
from history import (
    DEFAULT_RESULT_DIR,
    OperationHistory,
    list_saved_results,
    load_analysis_result,
    save_analysis_result,
)
from validators import (
    NavigationRequest,
    ValidationError,
    ask_choice,
    ask_float,
    ask_int,
    ask_mapping,
    ask_multi_choice,
    ask_text,
    ask_with,
    ask_yes_no,
)

TYPE_LABELS = {NUMERICAL: "数值型", TEXT: "文本型", DATE: "日期型"}
DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"), ("空格", " "), ("换行符", "\n")]
TEXT_MARK_OPTIONS = [("单引号 '", "single"), ('双引号 "', "double"), ("不加标记", "none")]
CASE_OPTIONS = [("不转换", "none"), ("全部大写", "upper"), ("全部小写", "lower"), ("首字母大写", "title")]
DATE_OPTIONS = [("YYYY-MM-DD", "date"), ("YYYY-MM-DDTHH:MM:SS", "datetime")]
CSV_DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("制表符 \\t", "\t"), ("竖线 |", "|")]
ENCODING_OPTIONS = ["utf-8", "utf-8-sig", "gbk", "自定义编码"]


def _pick(prompt, options):
    """从 (标签, 值) 列表中选择，返回对应的值。"""
    index = ask_choice(prompt, [label for label, _ in options])
    return options[index][1]


def format_stats(column, stats):
    """将描述性统计结果格式化为可读文本。"""
    lines = [f"字段：{column}"]
    if "mean" in stats:
        quartiles = stats["quartiles"]
        lines.extend([
            "类型：数值字段",
            f"均值：{stats['mean']:.4f}",
            f"中位数：{stats['median']:.4f}",
            f"标准差：{stats['std']:.4f}",
            f"极差：{stats['range']:.4f}",
            f"25% 分位数（Q1）：{quartiles['25%']:.4f}",
            f"75% 分位数（Q3）：{quartiles['75%']:.4f}",
        ])
    else:
        lines.append("类型：分类字段")
        lines.append(f"唯一值数量：{stats['unique_count']}")
        lines.append(f"众数：{stats['mode']}")
        lines.append(f"{'取值':<20}{'频数':>8}{'频率':>10}")
        for value, count in stats["counts"].items():
            rate = stats["frequencies"][value] * 100
            lines.append(f"{str(value):<20}{count:>8}{rate:>9.2f}%")
    return "\n".join(lines)


def describe_rule(rule):
    kind = rule.get("type")
    column = rule.get("column")
    if kind == "enum":
        return f"[枚举替换] 字段={column}，映射={rule.get('mapping')}"
    if kind == "numeric":
        return (f"[数值格式化] 字段={column}，小数位={rule.get('decimal_places')}，"
                f"百分比={'是' if rule.get('as_percentage') else '否'}，"
                f"科学计数法={'是' if rule.get('scientific') else '否'}")
    if kind == "date":
        return f"[日期标准化] 字段={column}，目标格式={rule.get('target_format')}"
    if kind == "string":
        return (f"[字符串处理] 字段={column}，大小写={rule.get('case_conversion')}，"
                f"去空格={'是' if rule.get('remove_spaces') else '否'}，"
                f"过滤特殊字符={'是' if rule.get('filter_special') else '否'}")
    return f"[未知规则] {rule}"


class CommandLineApp:
    """命令行应用：维护会话状态并驱动各功能菜单。"""

    def __init__(self):
        self.file_path = None
        self.data_file = None
        self.sheet_names = []
        self.originals = {}
        self.working = {}
        self.active_sheet = None
        self.preview_rows = 10
        self.formatting_rules = []
        self.history = OperationHistory()
        self.result_dir = DEFAULT_RESULT_DIR
        self._handlers = {
            "1": self.data_import_menu,
            "2": self.format_menu,
            "3": self.cleaning_menu,
            "4": self.analysis_menu,
            "5": self.split_export_menu,
            "6": self.history_menu,
        }

    # ------------------------------------------------------------------
    # 主循环与菜单
    # ------------------------------------------------------------------

    def run(self):
        print("=" * 56)
        print("命令行数据预处理与分析工具")
        print("提示：在任意输入处输入 q 返回主菜单；输入 g1~g6 直接切换到对应功能。")
        print("=" * 56)
        target = None
        while True:
            try:
                if target is None or target == "main":
                    choice = self._main_menu()
                else:
                    choice = target
                target = None
                if choice == "0":
                    print("程序已退出，再见！")
                    return
                self._handlers[choice]()
            except NavigationRequest as nav:
                target = nav.target
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                return

    def _main_menu(self):
        return self._menu("主菜单", [
            ("1", "数据导入与预览"),
            ("2", "数据格式操作"),
            ("3", "数据内容清洗"),
            ("4", "统计分析"),
            ("5", "数据拆分与导出"),
            ("6", "操作历史与结果管理"),
            ("0", "退出程序"),
        ])

    def _menu(self, title, items):
        print(f"\n----- {title} -----")
        for key, label in items:
            print(f"  {key}. {label}")
        valid = {key for key, _ in items}

        def parser(text):
            if text not in valid:
                raise ValidationError("无效的菜单编号，请重新输入。")
            return text

        return ask_with("请输入功能编号：", parser)

    def _submenu(self, title, actions):
        items = [(key, label) for key, label, _ in actions] + [("0", "返回主菜单")]
        handlers = {key: func for key, _, func in actions}
        while True:
            choice = self._menu(title, items)
            if choice == "0":
                return
            try:
                handlers[choice]()
            except (NavigationRequest, EOFError, KeyboardInterrupt):
                raise
            except Exception as exc:
                message = exc.message if isinstance(exc, ValidationError) else str(exc)
                print(f"操作失败：{message}")

    # ------------------------------------------------------------------
    # 通用工具
    # ------------------------------------------------------------------

    def _active_df(self):
        if self.active_sheet is None or self.active_sheet not in self.working:
            raise ValidationError("请先导入数据（主菜单 1 → 导入 Excel 文件）。")
        return self.working[self.active_sheet]

    def _set_active_df(self, df):
        self.working[self.active_sheet] = df

    def _pick_column(self, prompt, columns):
        if not columns:
            raise ValidationError("没有可选的字段。")
        return columns[ask_choice(prompt, columns)]

    def _pick_columns(self, prompt, columns):
        if not columns:
            raise ValidationError("没有可选的字段。")
        return [columns[i] for i in ask_multi_choice(prompt, columns)]

    @staticmethod
    def _numeric_columns(df):
        return [column for column in df.columns if is_numeric_field(df[column])]

    @staticmethod
    def _date_columns(df):
        return [column for column in df.columns if classify_field(df[column]) == DATE]

    @staticmethod
    def _text_columns(df):
        return [column for column in df.columns if classify_field(df[column]) == TEXT]

    def _record(self, operation_type, parameters):
        self.history.add(operation_type, parameters)

    def _preview(self, df):
        print(f"显示前 {min(self.preview_rows, len(df))} 行（共 {len(df)} 行）：")
        print(df.head(self.preview_rows).to_string())

    def _emit(self, title, text, operation_type, parameters):
        """输出分析结果、写入历史，并询问是否保存到文件。"""
        print(f"\n===== {title} =====")
        print(text)
        record = self.history.add(operation_type, parameters, content=text)
        if ask_yes_no("是否将本次结果保存到文件？", default=False):
            saved = save_analysis_result(text, self.result_dir)
            record.result_id = saved.result_id
            print(f"结果已保存，结果编号：{saved.result_id}，目录：{self.result_dir}")

    def _ask_output_dir(self):
        return ask_text("请输入输出目录（直接回车默认 output）：", default="output")

    def _ask_rules_usage(self):
        if not self.formatting_rules:
            return None
        if ask_yes_no("是否应用已配置的格式化规则？", default=True):
            return list(self.formatting_rules)
        return None

    # ------------------------------------------------------------------
    # 1. 数据导入与预览
    # ------------------------------------------------------------------

    def data_import_menu(self):
        self._submenu("数据导入与预览", [
            ("1", "导入 Excel 文件", self._import_file),
            ("2", "查看数据元数据", self._show_metadata),
            ("3", "数据预览", self._preview_data),
            ("4", "设置预览行数", self._set_preview_rows),
            ("5", "切换当前工作表", self._switch_sheet),
            ("6", "恢复当前工作表为原始数据", self._restore_original),
        ])

    def _import_file(self):
        path = validate_file_path(ask_text("请输入 Excel 文件路径（.xlsx/.xls）："))
        sheets = list_worksheets(path)
        print(f"识别到 {len(sheets)} 个工作表：")
        for index, name in enumerate(sheets, 1):
            print(f"  {index}. {name}")
        mode = ask_choice("请选择导入方式：", ["选择单个工作表", "批量导入全部工作表"])
        if mode == 0:
            selected = [sheets[ask_choice("请选择要导入的工作表：", sheets)]]
        else:
            selected = list(sheets)
        data = load_worksheets(path, selected)

        self.file_path = path
        self.data_file = build_data_file(path, len(sheets))
        self.sheet_names = sheets
        self.originals = data
        self.working = {name: df.copy() for name, df in data.items()}
        self.formatting_rules = []
        if len(selected) == 1:
            self.active_sheet = selected[0]
        else:
            self.active_sheet = selected[ask_choice("请选择当前操作的工作表：", selected)]
        self._record("数据导入", f"文件={path};工作表={','.join(selected)}")
        print(f"导入成功：已加载 {len(selected)} 个工作表，当前工作表：{self.active_sheet}")

    def _show_metadata(self):
        df = self._active_df()
        meta = parse_metadata(df)
        print(f"\n当前工作表：{self.active_sheet}（记录数 {meta['row_count']}，字段数 {meta['column_count']}）")
        rows = [
            {
                "字段名": field["name"],
                "数据类型": TYPE_LABELS.get(field["dataType"], field["dataType"]),
                "唯一值数": field["distinctCount"],
                "缺失率": f"{field['missingRate'] * 100:.2f}%",
            }
            for field in meta["fields"]
        ]
        if rows:
            print(pd.DataFrame(rows).to_string(index=False))
        else:
            print("该工作表没有字段。")
        records = meta["records"]
        print(f"记录级缺失统计：完整记录 {records['complete']} 条，"
              f"含缺失记录 {records['incomplete']} 条（占比 {records['incomplete_rate'] * 100:.2f}%）")

    def _preview_data(self):
        self._preview(self._active_df())

    def _set_preview_rows(self):
        self.preview_rows = ask_int(
            f"请输入预览行数（1-1000，直接回车保持 {self.preview_rows}）：",
            1, 1000, default=self.preview_rows,
        )
        print(f"预览行数已设置为 {self.preview_rows}。")

    def _switch_sheet(self):
        names = list(self.working)
        if len(names) <= 1:
            print("当前仅有一个已导入的工作表。")
            return
        self.active_sheet = names[ask_choice("请选择当前工作表：", names)]
        print(f"当前工作表已切换为：{self.active_sheet}")

    def _restore_original(self):
        self._active_df()
        self.working[self.active_sheet] = self.originals[self.active_sheet].copy()
        self._record("恢复原始数据", f"工作表={self.active_sheet}")
        print("已恢复为原始数据。")

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------

    def format_menu(self):
        self._submenu("数据格式操作", [
            ("1", "行转列（按聚合键合并值）", self._row_to_column),
            ("2", "列转行（逐行模式，逗号分隔）", self._column_to_row),
            ("3", "添加枚举值替换规则", self._add_enum_rule),
            ("4", "添加数值格式化规则", self._add_numeric_rule),
            ("5", "添加日期标准化规则（ISO 8601）", self._add_date_rule),
            ("6", "添加字符串处理规则", self._add_string_rule),
            ("7", "查看已配置的格式化规则", self._view_rules),
            ("8", "预览格式化规则效果", self._preview_rules),
            ("9", "将格式化规则应用到当前数据", self._apply_rules),
            ("10", "清空格式化规则", self._clear_rules),
        ])

    def _row_to_column(self):
        df = self._active_df()
        columns = list(df.columns)
        keys = self._pick_columns("请选择聚合键字段（可多选，用逗号分隔编号）：", columns)
        value_candidates = [column for column in columns if column not in keys]
        value = self._pick_column("请选择值字段：", value_candidates)
        delimiter = _pick("请选择分隔符：", DELIMITER_OPTIONS)
        connector = ask_text("请输入中间连接符（可留空直接回车）：", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空直接回车）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空直接回车）：", allow_empty=True)
        result = row_to_column(df, keys, value, delimiter, connector, prefix, suffix)
        self._set_active_df(result)
        self._record(
            "行转列",
            f"聚合键={keys};值字段={value};分隔符={delimiter!r};连接符={connector!r};"
            f"前缀={prefix!r};后缀={suffix!r}",
        )
        print(f"行转列完成，结果共 {len(result)} 行。")
        self._preview(result)

    def _column_to_row(self):
        df = self._active_df()
        columns = self._pick_columns("请选择需要合并的字段（可多选）：", list(df.columns))
        mark = _pick("请选择文本标记方式：", TEXT_MARK_OPTIONS)
        connector = ask_text("请输入中间连接符（可留空直接回车，逗号分隔符固定）：", allow_empty=True)
        prefix = ask_text("请输入前缀文本（可留空直接回车）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空直接回车）：", allow_empty=True)
        result = column_to_row(df, columns, mark, connector, prefix, suffix)
        self._set_active_df(result)
        self._record(
            "列转行",
            f"字段={columns};文本标记={mark};连接符={connector!r};前缀={prefix!r};后缀={suffix!r}",
        )
        print(f"列转行完成，结果共 {len(result)} 行。")
        self._preview(result)

    def _add_enum_rule(self):
        df = self._active_df()
        column = self._pick_column("请选择需要替换枚举值的字段：", list(df.columns))
        mapping = ask_mapping("请输入枚举映射（格式：原值=新值，多组用逗号分隔）：")
        self.formatting_rules.append({"type": "enum", "column": column, "mapping": mapping})
        self._record("添加枚举替换规则", f"字段={column};映射={mapping}")
        print("已添加枚举值替换规则（可通过预览或应用操作生效）。")

    def _add_numeric_rule(self):
        df = self._active_df()
        column = self._pick_column("请选择数值字段：", self._numeric_columns(df))
        decimal_places = ask_int("请输入小数位数（0-10，直接回车默认 2）：", 0, 10, default=2)
        as_percentage = ask_yes_no("是否转换为百分比显示？", default=False)
        scientific = ask_yes_no("是否使用科学计数法？", default=False)
        rule = {
            "type": "numeric",
            "column": column,
            "decimal_places": decimal_places,
            "as_percentage": as_percentage,
            "scientific": scientific,
        }
        self.formatting_rules.append(rule)
        self._record("添加数值格式化规则", describe_rule(rule))
        print("已添加数值格式化规则。")

    def _add_date_rule(self):
        df = self._active_df()
        column = self._pick_column("请选择日期字段：", self._date_columns(df))
        target = _pick("请选择目标日期格式（ISO 8601）：", DATE_OPTIONS)
        rule = {"type": "date", "column": column, "target_format": target}
        self.formatting_rules.append(rule)
        self._record("添加日期标准化规则", describe_rule(rule))
        print("已添加日期标准化规则。")

    def _add_string_rule(self):
        df = self._active_df()
        column = self._pick_column("请选择文本字段：", self._text_columns(df))
        case_conversion = _pick("请选择大小写转换方式：", CASE_OPTIONS)
        remove_spaces = ask_yes_no("是否去除所有空白字符？", default=False)
        filter_special = ask_yes_no("是否过滤特殊字符（保留字母、数字、下划线和中文）？", default=False)
        rule = {
            "type": "string",
            "column": column,
            "case_conversion": case_conversion,
            "remove_spaces": remove_spaces,
            "filter_special": filter_special,
        }
        self.formatting_rules.append(rule)
        self._record("添加字符串处理规则", describe_rule(rule))
        print("已添加字符串处理规则。")

    def _view_rules(self):
        if not self.formatting_rules:
            print("暂无已配置的格式化规则。")
            return
        for index, rule in enumerate(self.formatting_rules, 1):
            print(f"  {index}. {describe_rule(rule)}")

    def _preview_rules(self):
        df = self._active_df()
        if not self.formatting_rules:
            raise ValidationError("尚未配置格式化规则。")
        result = apply_formatting_rules(df, self.formatting_rules)
        print("格式化规则预览：")
        self._preview(result)

    def _apply_rules(self):
        df = self._active_df()
        if not self.formatting_rules:
            raise ValidationError("尚未配置格式化规则。")
        result = apply_formatting_rules(df, self.formatting_rules)
        self._set_active_df(result)
        self._record("应用格式化规则", f"规则数={len(self.formatting_rules)}")
        self.formatting_rules = []
        print("格式化规则已应用到当前数据，并已清空规则列表。")
        self._preview(result)

    def _clear_rules(self):
        self.formatting_rules = []
        print("已清空全部格式化规则。")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------

    def cleaning_menu(self):
        self._submenu("数据内容清洗", [
            ("1", "缺失值统计（按记录维度）", self._missing_statistics),
            ("2", "删除缺失记录", self._delete_missing),
            ("3", "缺失值填充（仅数值字段）", self._fill_missing),
            ("4", "IQR 异常值检测", self._iqr_detection),
            ("5", "Z-score 标准化与异常检测", self._zscore_normalization),
            ("6", "异常值处理（标记或替换）", self._handle_outliers),
        ])

    def _missing_statistics(self):
        df = self._active_df()
        records = parse_metadata(df)["records"]
        print(f"\n===== 缺失值统计（按记录）：{self.active_sheet} =====")
        print(f"总记录数：{records['total']}")
        print(f"完整记录数：{records['complete']}")
        print(f"含缺失值记录数：{records['incomplete']}")
        print(f"含缺失值记录占比：{records['incomplete_rate'] * 100:.2f}%")

    def _delete_missing(self):
        df = self._active_df()
        scope = ask_choice("请选择删除范围：", ["任一字段缺失即删除整条记录", "仅针对指定字段判断"])
        subset = None
        if scope == 1:
            subset = self._pick_columns("请选择用于判断缺失的字段（可多选）：", list(df.columns))
        result = delete_missing_rows(df, subset)
        removed = len(df) - len(result)
        self._set_active_df(result)
        self._record("删除缺失记录", f"字段={subset if subset else '全部'};删除记录数={removed}")
        print(f"已删除 {removed} 条含缺失值的记录，剩余 {len(result)} 条。")

    def _fill_missing(self):
        df = self._active_df()
        column = self._pick_column("请选择需要填充的数值字段：", self._numeric_columns(df))
        index = ask_choice("请选择填充方式：", ["均值", "中位数", "众数", "自定义值"])
        if index == 3:
            method = str(ask_float("请输入自定义填充值："))
        else:
            method = ["mean", "median", "mode"][index]
        before = int(df[column].isna().sum())
        result = handle_missing_values_fill(df, column, method)
        after = int(result[column].isna().sum())
        self._set_active_df(result)
        self._record("缺失值填充", f"字段={column};方法={method};填充数={before - after}")
        print(f"填充完成，共填充 {before - after} 个缺失值。")

    def _iqr_detection(self):
        df = self._active_df()
        column = self._pick_column("请选择数值字段：", self._numeric_columns(df))
        lower, upper = iqr_bounds(df[column])
        outliers = detect_outliers_iqr(df, column)
        text = (
            f"字段：{column}\n"
            f"IQR 下界：{lower:.4f}\n"
            f"IQR 上界：{upper:.4f}\n"
            f"异常记录数：{len(outliers)}（占比 {len(outliers) / len(df) * 100:.2f}%）"
        )
        if len(outliers):
            text += "\n异常记录预览：\n" + outliers.head(self.preview_rows).to_string()
        self._emit("IQR 异常值检测", text, "IQR异常检测", f"字段={column}")

    def _zscore_normalization(self):
        df = self._active_df()
        column = self._pick_column("请选择数值字段：", self._numeric_columns(df))
        threshold = ask_float("请输入 Z-score 阈值（大于 0，常用值 3）：")
        if threshold <= 0:
            raise ValidationError("阈值必须大于 0。")
        outliers = detect_outliers_zscore(df, column, threshold)
        text = (
            f"字段：{column}\n"
            f"Z-score 阈值：{threshold}\n"
            f"超出阈值的异常记录数：{len(outliers)}"
        )
        self._emit("Z-score 异常值检测", text, "Z-score检测", f"字段={column};阈值={threshold}")
        if ask_yes_no("是否添加 Z-score 标准化列（新增 <字段>_Z分数）？", default=True):
            self._set_active_df(zscore_transform(df, column))
            self._record("Z-score标准化", f"字段={column}")
            print("已添加 Z-score 标准化列。")

    def _handle_outliers(self):
        df = self._active_df()
        column = self._pick_column("请选择数值字段：", self._numeric_columns(df))
        method_index = ask_choice("请选择异常检测方法：", ["IQR（四分位距）", "Z-score"])
        method = "iqr" if method_index == 0 else "zscore"
        threshold = None
        if method == "zscore":
            threshold = ask_float("请输入 Z-score 阈值（大于 0）：")
            if threshold <= 0:
                raise ValidationError("阈值必须大于 0。")
        action_index = ask_choice("请选择处理方式：", ["标记异常值（新增标记列）", "替换异常值（截断至边界）"])
        action = "mark" if action_index == 0 else "replace"
        result = handle_outliers(df, column, method, action, threshold)
        if method == "iqr":
            count = len(detect_outliers_iqr(df, column))
        else:
            count = len(detect_outliers_zscore(df, column, threshold))
        self._set_active_df(result)
        self._record("异常值处理", f"字段={column};方法={method};处理方式={action};异常数={count}")
        print(f"处理完成，共识别异常值 {count} 个。")

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------

    def analysis_menu(self):
        self._submenu("统计分析", [
            ("1", "单字段描述性统计", self._descriptive_single),
            ("2", "全部字段描述性统计", self._descriptive_all),
            ("3", "数值字段频数分布（分箱）", self._frequency_distribution),
            ("4", "字段相关性分析（Pearson/Spearman）", self._correlation),
        ])

    def _descriptive_single(self):
        df = self._active_df()
        column = self._pick_column("请选择字段：", list(df.columns))
        stats = get_descriptive_stats(df, column)
        self._emit("描述性统计", format_stats(column, stats), "描述性统计", f"字段={column}")

    def _descriptive_all(self):
        df = self._active_df()
        parts = []
        for column in df.columns:
            try:
                parts.append(format_stats(column, get_descriptive_stats(df, column)))
            except Exception as exc:
                parts.append(f"字段：{column}\n无法计算：{exc}")
        self._emit("全部字段描述性统计", "\n\n".join(parts), "描述性统计", "全部字段")

    def _frequency_distribution(self):
        df = self._active_df()
        column = self._pick_column("请选择数值字段：", self._numeric_columns(df))
        bins = ask_int("请输入分箱数（2-100，直接回车默认 10）：", 2, 100, default=10)
        method_index = ask_choice("请选择分箱方式：", ["等宽分箱", "等频分箱"])
        method = "equal_width" if method_index == 0 else "equal_frequency"
        table = frequency_distribution(df, column, bins, method)
        text = f"字段：{column}，分箱方式：{'等宽' if method == 'equal_width' else '等频'}，分箱数：{bins}\n"
        text += table.to_string(index=False)
        self._emit("频数分布", text, "频数分布", f"字段={column};分箱数={bins};方式={method}")

    def _correlation(self):
        df = self._active_df()
        numeric = self._numeric_columns(df)
        if len(numeric) < 2:
            raise ValidationError("相关性分析至少需要两个数值字段。")
        columns = self._pick_columns("请选择参与相关性分析的数值字段（至少两个）：", numeric)
        if len(columns) < 2:
            raise ValidationError("请至少选择两个数值字段。")
        method_index = ask_choice("请选择相关系数方法：", ["Pearson（线性相关）", "Spearman（秩相关）"])
        method = "pearson" if method_index == 0 else "spearman"
        matrix = correlation_analysis(df, columns, method)
        text = f"相关系数矩阵（{method}）：\n" + matrix.round(4).to_string()
        self._emit("相关性分析", text, "相关性分析", f"字段={columns};方法={method}")

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------

    def split_export_menu(self):
        self._submenu("数据拆分与导出", [
            ("1", "按分类字段拆分并导出为独立 Excel 文件", self._split_to_excel),
            ("2", "批量导出为 CSV", self._export_csv),
        ])

    def _split_to_excel(self):
        df = self._active_df()
        column = self._pick_column("请选择用于拆分的分类字段：", list(df.columns))
        groups = split_by_field(df, column)
        items = build_split_sheets(groups)
        print(f"共拆分为 {len(items)} 组：")
        for name, value, subset in items:
            note = "（名称已修正为合法工作表名）" if name != value else ""
            print(f"  取值 {value!r} -> 工作表 {name!r}，{len(subset)} 条记录 {note}")
        rules = self._ask_rules_usage()
        output_dir = self._ask_output_dir()
        paths = export_split_excel(items, output_dir, rules)
        print("导出完成，生成文件：")
        for path in paths:
            print(f"  {path}")
        self._record("拆分导出Excel", f"字段={column};组数={len(items)};目录={output_dir};应用规则={rules is not None}")

    def _export_csv(self):
        scope = ask_choice("请选择导出范围：", ["当前工作表", "全部已导入的工作表（批量）"])
        if scope == 0:
            sheets = [(self.active_sheet, self._active_df())]
        else:
            sheets = list(self.working.items())
        if not sheets:
            raise ValidationError("没有可导出的数据。")
        delimiter = _pick("请选择分隔符：", CSV_DELIMITER_OPTIONS)
        encoding_index = ask_choice("请选择文件编码：", ENCODING_OPTIONS)
        if encoding_index == 3:
            encoding = ask_text("请输入自定义编码名称（如 big5）：")
        else:
            encoding = ENCODING_OPTIONS[encoding_index]
        validate_encoding(encoding)
        rules = self._ask_rules_usage()
        output_dir = self._ask_output_dir()
        paths = export_sheets_csv(sheets, output_dir, delimiter, encoding, rules)
        print("CSV 导出完成，生成文件：")
        for path in paths:
            print(f"  {path}")
        self._record("批量导出CSV", f"文件数={len(paths)};分隔符={delimiter!r};编码={encoding};目录={output_dir}")

    # ------------------------------------------------------------------
    # 6. 操作历史与结果管理
    # ------------------------------------------------------------------

    def history_menu(self):
        self._submenu("操作历史与结果管理", [
            ("1", "查看操作历史", self._view_history),
            ("2", "查看并保存历史分析结果", self._view_history_result),
            ("3", "查看已保存的结果列表", self._list_saved_results),
            ("4", "加载并显示已保存的结果", self._load_saved_result),
        ])

    def _view_history(self):
        records = self.history.records()
        if not records:
            print("暂无操作记录。")
            return
        for index, record in enumerate(records, 1):
            timestamp = record.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            suffix = " | 含分析结果" if record.content else ""
            print(f"  {index}. [{timestamp}] {record.operation_type} | {record.parameters}{suffix}")

    def _view_history_result(self):
        records = [record for record in self.history.records() if record.content]
        if not records:
            print("暂无包含分析结果的历史记录。")
            return
        labels = [
            f"[{record.timestamp.strftime('%H:%M:%S')}] {record.operation_type}"
            for record in records
        ]
        record = records[ask_choice("请选择要查看的历史结果：", labels)]
        print(record.content)
        if ask_yes_no("是否将该结果保存到文件？", default=False):
            saved = save_analysis_result(record.content, self.result_dir)
            record.result_id = saved.result_id
            print(f"结果已保存，结果编号：{saved.result_id}")

    def _list_saved_results(self):
        results = list_saved_results(self.result_dir)
        if not results:
            print(f"目录 {self.result_dir} 中暂无已保存的结果。")
            return
        for result in results:
            summary = result.content.strip().splitlines()[0][:40] if result.content.strip() else ""
            print(f"  编号 {result.result_id} | 保存时间 {result.saved_at:%Y-%m-%d %H:%M:%S} | {summary}")

    def _load_saved_result(self):
        result_id = ask_text("请输入要加载的结果编号：")
        result = load_analysis_result(result_id, self.result_dir)
        print(f"\n===== 已保存结果 {result.result_id}（保存时间：{result.saved_at:%Y-%m-%d %H:%M:%S}）=====")
        print(result.content)
