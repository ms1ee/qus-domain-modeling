"""命令行交互界面：主菜单、子菜单、状态管理与各功能入口。"""

import os

import pandas as pd

from src import analysis, data_io
from src import data_processor as dp
from src import exporter
from src.history import OperationHistory
from src.validators import (
    ValidationError,
    parse_column_list,
    parse_float,
    parse_mapping,
    parse_optional_int,
    parse_yes_no,
    read_input,
    validate_column,
    validate_encoding,
    validate_file_path,
    validate_json_file_path,
)

BACK = "back"
EXIT = "exit"

MAIN_MENU = [
    ("1", "数据导入", "import"),
    ("2", "数据格式操作", "format"),
    ("3", "数据内容清洗", "clean"),
    ("4", "统计分析", "stats"),
    ("5", "数据拆分与导出", "export"),
    ("6", "操作历史记录", "history"),
]

ROW_DELIMITERS = {
    "1": (",", "逗号(,)"),
    "2": (";", "分号(;)"),
    "3": ("|", "竖线(|)"),
    "4": (" ", "空格"),
    "5": ("\n", "换行符"),
}
CSV_DELIMITERS = {
    "1": (",", "逗号(,)"),
    "2": (";", "分号(;)"),
    "3": ("\t", "制表符"),
    "4": ("|", "竖线(|)"),
}
TEXT_MARK_CHOICES = {
    "1": (dp.TEXT_MARK_NONE, "不加标记"),
    "2": (dp.TEXT_MARK_SINGLE, "单引号 '"),
    "3": (dp.TEXT_MARK_DOUBLE, "双引号 \""),
}
STRING_MODE_CHOICES = {
    "1": ("upper", "转大写"),
    "2": ("lower", "转小写"),
    "3": ("title", "首字母大写"),
    "4": ("remove_spaces", "去除空格"),
    "5": ("filter_special", "过滤特殊字符"),
}
BINNING_CHOICES = {
    "1": ("equal_width", "等宽分箱"),
    "2": ("equal_frequency", "等频分箱"),
}
CORRELATION_CHOICES = {
    "1": ("pearson", "Pearson"),
    "2": ("spearman", "Spearman"),
}


class Jump:
    """子菜单中通过 #编号 直接切换到其他主菜单功能。"""

    def __init__(self, key):
        self.key = key


class App:
    """命令行应用状态与菜单控制器。"""

    def __init__(self):
        self.file_info = None
        self.sheets = {}
        self.current_sheet = None
        self.df = None
        self.rule = dp.FormattingRule()
        self.history = OperationHistory()
        self.preview_rows = 10
        self.output_dir = os.path.join(os.getcwd(), "output")
        self.handlers = {
            "import": self.import_menu,
            "format": self.format_menu,
            "clean": self.clean_menu,
            "stats": self.stats_menu,
            "export": self.export_menu,
            "history": self.history_menu,
        }

    # ------------------------------------------------------------ 主循环

    def run(self):
        print("=" * 50)
        print("  命令行数据预处理与分析工具")
        print("=" * 50)
        target = None
        while True:
            if target is None:
                target = self._main_menu()
                if target == EXIT:
                    print("感谢使用，再见！")
                    break
            target = self.handlers[target]()

    def _main_menu(self):
        print("\n========== 主菜单 ==========")
        for number, label, _ in MAIN_MENU:
            print(f"{number}. {label}")
        print("0. 退出程序")
        while True:
            raw = read_input("请选择功能编号: ")
            if raw == "0":
                return EXIT
            for number, _, key in MAIN_MENU:
                if raw == number:
                    return key
            print("输入无效，请输入菜单中的编号。")

    def _submenu(self, title, options):
        print(f"\n----- {title} -----")
        for index, option in enumerate(options, 1):
            print(f"{index}. {option}")
        print("0. 返回主菜单    （输入 #编号 可直接切换功能，如 #2）")
        while True:
            raw = read_input("请选择操作: ")
            if raw == "0":
                return BACK
            if raw.startswith("#"):
                target = raw[1:]
                for number, _, key in MAIN_MENU:
                    if target == number:
                        return Jump(key)
                print("切换功能编号无效，请重新输入。")
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return int(raw) - 1
            print("输入无效，请输入菜单中的编号。")

    def _run_menu(self, title, options, actions):
        while True:
            choice = self._submenu(title, options)
            if choice == BACK:
                return None
            if isinstance(choice, Jump):
                return choice.key
            try:
                actions[choice]()
            except Exception as exc:  # 统一转换为中文错误提示，保证菜单可继续使用
                print(f"错误：{exc}")

    # ------------------------------------------------------------ 通用辅助

    def _require_data(self):
        if self.df is None:
            raise ValidationError("请先导入数据并选择工作表。")

    def _require_file(self):
        if self.file_info is None:
            raise ValidationError("请先导入 Excel 文件。")

    def _record(self, operation_type, result):
        self.history.record(operation_type, result)

    def _print_columns(self, columns):
        for index, column in enumerate(columns, 1):
            print(f"  {index}. {column}")

    def _ask_column(self, prompt, columns):
        cols = [str(c) for c in columns]
        if not cols:
            raise ValidationError("当前数据没有可用字段。")
        print("可选字段：")
        self._print_columns(cols)
        raw = read_input(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(cols):
            return cols[int(raw) - 1]
        return validate_column(raw, cols)

    def _numeric_columns(self):
        self._require_data()
        return [str(c) for c in self.df.columns if analysis.is_numeric_column(self.df[c])]

    def _ask_numeric_column(self, prompt):
        cols = self._numeric_columns()
        if not cols:
            raise ValidationError("当前数据没有数值型字段。")
        return self._ask_column(prompt, cols)

    def _choose(self, title, choices):
        print(f"{title}：")
        for key, (_, label) in choices.items():
            print(f"  {key}. {label}")
        raw = read_input("请输入编号: ")
        if raw not in choices:
            raise ValidationError("选择的编号无效，请重新操作。")
        return choices[raw][0]

    def _show_df(self, df, title, rows=None):
        print(f"\n{title}")
        print(df.head(rows).to_string() if rows else df.to_string())

    def _activate_sheet(self, name):
        self.current_sheet = name
        self.df = self.sheets[name].copy()
        print(f"当前工作表：{name}（{len(self.df)} 行 × {self.df.shape[1]} 列）")

    def _resolve_sheet(self, item, names):
        if item.isdigit() and 1 <= int(item) <= len(names):
            return names[int(item) - 1]
        if item in names:
            return item
        raise ValidationError(f"工作表 '{item}' 不存在。")

    def _offer_replace(self, result):
        if parse_yes_no(read_input("是否将结果设为当前工作数据？(y/n，默认y): "), default=True):
            self.df = result.reset_index(drop=True)
            print("已更新当前工作数据。")

    # ------------------------------------------------------------ 数据导入

    def import_menu(self):
        options = [
            "导入 Excel 文件",
            "查看工作簿与工作表信息",
            "选择单个工作表",
            "批量导入多个工作表（纵向合并）",
            "查看数据元信息",
            "数据预览",
            "设置预览行数",
        ]
        actions = [
            self._import_file,
            self._show_workbook_info,
            self._select_sheet,
            self._batch_import_sheets,
            self._show_metadata,
            self._preview,
            self._set_preview_rows,
        ]
        return self._run_menu("数据导入", options, actions)

    def _import_file(self):
        path = validate_file_path(read_input("请输入 Excel 文件路径(.xlsx/.xls): "))
        info, sheets = data_io.load_excel_file(path)
        self.file_info = info
        self.sheets = sheets
        self.current_sheet = None
        self.df = None
        print(f"导入成功：{info.fileName}，共 {info.worksheetCount} 个工作表："
              f"{'、'.join(info.sheetNames)}")
        self._activate_sheet(info.sheetNames[0])
        self._record("数据导入", f"文件 {info.fileName}；工作表：{'、'.join(info.sheetNames)}")

    def _show_workbook_info(self):
        self._require_file()
        print(f"文件：{self.file_info.fileName}（{self.file_info.format}）")
        print(f"工作表数量：{self.file_info.worksheetCount}")
        rows = [{"工作表名称": w.name, "数据行数": w.rowCount, "字段数": w.columnCount}
                for w in data_io.list_worksheets(self.sheets)]
        print(pd.DataFrame(rows).to_string(index=False))

    def _select_sheet(self):
        self._require_file()
        names = self.file_info.sheetNames
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        raw = read_input("请输入工作表编号或名称: ")
        self._activate_sheet(self._resolve_sheet(raw, names))

    def _batch_import_sheets(self):
        self._require_file()
        names = self.file_info.sheetNames
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        raw = read_input("请输入要批量导入的工作表编号或名称（多个用逗号分隔）: ")
        selected = []
        for item in [s.strip() for s in raw.split(",") if s.strip()]:
            name = self._resolve_sheet(item, names)
            if name not in selected:
                selected.append(name)
        if not selected:
            raise ValidationError("请至少选择一个工作表。")
        frames = []
        for name in selected:
            frame = self.sheets[name].copy()
            frame.insert(0, "来源工作表", name)
            frames.append(frame)
        self.df = pd.concat(frames, ignore_index=True, sort=False)
        self.current_sheet = "批量合并(" + "、".join(selected) + ")"
        print(f"批量导入完成：{len(selected)} 个工作表，合计 {len(self.df)} 行。")
        self._record("批量导入", f"工作表：{'、'.join(selected)}；合计 {len(self.df)} 行")

    def _show_metadata(self):
        self._require_data()
        rows = []
        for info in data_io.parse_metadata(self.df):
            rows.append({
                "字段名称": info.name,
                "数据类型": info.dataType,
                "缺失比例": f"{info.missingProportion:.2%}",
                "唯一值个数": info.distinctValueCount,
                "是否分类字段": "是" if info.isCategorical else "否",
            })
        print(pd.DataFrame(rows).to_string(index=False))
        print(f"记录数：{len(self.df)}，字段数：{self.df.shape[1]}")

    def _preview(self):
        self._require_data()
        prompt = f"预览行数（默认 {self.preview_rows}）: "
        rows = parse_optional_int(read_input(prompt), self.preview_rows, 1, 100000, "预览行数")
        self._show_df(data_io.preview_data(self.df, rows), f"前 {rows} 行数据预览：")

    def _set_preview_rows(self):
        raw = read_input(f"请输入默认预览行数（当前 {self.preview_rows}）: ")
        self.preview_rows = parse_optional_int(raw, self.preview_rows, 1, 1000, "预览行数")
        print(f"默认预览行数已设置为 {self.preview_rows}。")

    # ------------------------------------------------------------ 数据格式操作

    def format_menu(self):
        options = [
            "行列转换（行转列 / 列转行）",
            "枚举值替换",
            "数值格式化",
            "日期标准化（ISO 8601）",
            "字符串处理",
            "配置导出用格式化规则",
        ]
        actions = [
            self._row_column_transform,
            self._enum_replace,
            self._numeric_format,
            self._date_standardize,
            self._string_process,
            self._set_export_rule,
        ]
        return self._run_menu("数据格式操作", options, actions)

    def _row_column_transform(self):
        self._require_data()
        print("1. 行转列（按关键字段聚合）")
        print("2. 列转行（逐行合并，逗号分隔）")
        raw = read_input("请选择转换方向: ")
        if raw == "1":
            self._row_to_column()
        elif raw == "2":
            self._column_to_row()
        else:
            raise ValidationError("请输入 1 或 2。")

    def _row_to_column(self):
        columns = list(self.df.columns)
        key = self._ask_column("请输入聚合关键字段（名称或编号）: ", columns)
        values = parse_column_list(read_input("请输入要聚合的值字段（多个用逗号分隔）: "), columns)
        if key in values:
            raise ValidationError("关键字段不能同时作为值字段。")
        print("请选择元素分隔符：")
        delimiter = self._choose("分隔符", ROW_DELIMITERS)
        connector = read_input("中间连接符（可留空，插入在分隔符之后）: ")
        prefix = read_input("前缀文本（可留空）: ")
        suffix = read_input("后缀文本（可留空）: ")
        result = dp.row_to_column(self.df, key, values, delimiter=delimiter,
                                  connector=connector, prefix=prefix, suffix=suffix)
        self._show_df(result, "行转列结果：", 20)
        self._record("行转列", result)
        self._offer_replace(result)

    def _column_to_row(self):
        columns = list(self.df.columns)
        print("可选字段：")
        self._print_columns(columns)
        selected = parse_column_list(read_input("请输入要合并为一行文本的字段（多个用逗号分隔）: "), columns)
        mark = self._choose("文本标记方式", TEXT_MARK_CHOICES)
        connector = read_input("中间连接符（可留空，插入在逗号之后）: ")
        prefix = read_input("前缀文本（可留空）: ")
        suffix = read_input("后缀文本（可留空）: ")
        result = dp.column_to_row(self.df, selected, text_marking=mark, connector=connector,
                                  prefix=prefix, suffix=suffix)
        self._show_df(result, "列转行结果：", 20)
        self._record("列转行", result)
        self._offer_replace(result)

    def _enum_replace(self):
        self._require_data()
        column = self._ask_column("请输入要替换的字段（名称或编号）: ", self.df.columns)
        mapping = parse_mapping(read_input("请输入映射关系（格式：原值=新值；原值=新值）: "))
        self.df = dp.replace_enum_values(self.df, column, mapping)
        self.rule.enum_mappings[column] = mapping
        print(f"字段 '{column}' 枚举替换完成，共 {len(mapping)} 组映射（已保存到导出规则）。")
        self._show_df(self.df[[column]], "替换后预览：", self.preview_rows)
        self._record("枚举值替换", f"字段 {column}：{mapping}")

    def _numeric_format(self):
        column = self._ask_numeric_column("请输入要格式化的数值字段（名称或编号）: ")
        decimals = parse_optional_int(read_input("小数位数（默认 2）: "), 2, 0, 10, "小数位数")
        percentage = parse_yes_no(read_input("是否按百分比显示？(y/n，默认n): "), default=False)
        scientific = parse_yes_no(read_input("是否使用科学计数法？(y/n，默认n): "), default=False)
        self.df = dp.format_numeric_column(self.df, column, decimals, percentage, scientific)
        print(f"字段 '{column}' 格式化完成。")
        self._show_df(self.df[[column]], "格式化后预览：", self.preview_rows)
        self._record("数值格式化", f"字段 {column}；小数位 {decimals}；百分比 {percentage}；科学计数法 {scientific}")

    def _date_standardize(self):
        self._require_data()
        column = self._ask_column("请输入要标准化的日期字段（名称或编号）: ", self.df.columns)
        self.df = dp.standardize_dates(self.df, column)
        print(f"字段 '{column}' 已按 ISO 8601 格式标准化。")
        self._show_df(self.df[[column]], "标准化后预览：", self.preview_rows)
        self._record("日期标准化", f"字段 {column}（ISO 8601）")

    def _string_process(self):
        self._require_data()
        column = self._ask_column("请输入要处理的文本字段（名称或编号）: ", self.df.columns)
        mode = self._choose("字符串处理模式", STRING_MODE_CHOICES)
        self.df = dp.process_strings(self.df, column, mode)
        print(f"字段 '{column}' 字符串处理完成。")
        self._show_df(self.df[[column]], "处理后预览：", self.preview_rows)
        self._record("字符串处理", f"字段 {column}；模式 {mode}")

    def _set_export_rule(self):
        current = self.rule
        decimals = parse_optional_int(
            read_input(f"导出时数值小数位数（当前 {current.decimal_places}）: "),
            current.decimal_places, 0, 10, "小数位数")
        percentage = parse_yes_no(read_input("导出时数值字段按百分比显示？(y/n，默认n): "), default=False)
        scientific = parse_yes_no(read_input("导出时数值字段使用科学计数法？(y/n，默认n): "), default=False)
        if percentage and scientific:
            raise ValidationError("百分比与科学计数法不能同时选择。")
        mode = self._choose("导出时文本字段处理模式", {"0": ("none", "不处理"), **STRING_MODE_CHOICES})
        print("日期字段导出格式固定为 ISO 8601。")
        self.rule = dp.FormattingRule(
            decimal_places=decimals,
            percentage=percentage,
            scientific_notation=scientific,
            date_format="ISO8601",
            string_processing_mode=mode,
            enum_mappings=current.enum_mappings,
        )
        print("导出用格式化规则已更新。")
        self._record("配置格式化规则", f"小数位 {decimals}；百分比 {percentage}；科学计数法 {scientific}；文本模式 {mode}")

    # ------------------------------------------------------------ 数据清洗

    def clean_menu(self):
        options = [
            "缺失值统计（按记录）",
            "删除含缺失值的记录",
            "缺失值填充（仅数值字段）",
            "IQR 异常值检测",
            "Z-score 标准化",
            "异常值处理（标记/替换）",
        ]
        actions = [
            self._missing_stats,
            self._delete_missing,
            self._fill_missing,
            self._iqr_detect,
            self._zscore_normalize,
            self._handle_outliers,
        ]
        return self._run_menu("数据内容清洗", options, actions)

    def _missing_stats(self):
        self._require_data()
        stats = dp.count_missing_by_record(self.df)
        print(f"总记录数：{stats['total_records']}")
        print(f"含缺失值的记录数：{stats['records_with_missing']}")
        print(f"缺失记录比例：{stats['missing_record_ratio']:.2%}")
        print("每条记录缺失字段数分布（缺失字段数: 记录数）：")
        for missing_count, records in stats["missing_field_distribution"].items():
            print(f"  {missing_count}: {records}")
        self._record("缺失值统计", stats)

    def _delete_missing(self):
        self._require_data()
        before = len(self.df)
        self.df = dp.delete_missing_records(self.df)
        print(f"已删除 {before - len(self.df)} 条含缺失值的记录，剩余 {len(self.df)} 条。")
        self._record("删除缺失记录", f"删除 {before - len(self.df)} 条，剩余 {len(self.df)} 条")

    def _fill_missing(self):
        column = self._ask_numeric_column("请输入要填充的数值字段（名称或编号）: ")
        print("填充方式：1. 均值  2. 中位数  3. 众数  4. 自定义值")
        raw = read_input("请选择填充方式: ")
        if raw == "1":
            method = "mean"
        elif raw == "2":
            method = "median"
        elif raw == "3":
            method = "mode"
        elif raw == "4":
            value = parse_float(read_input("请输入自定义填充数值: "), "自定义填充值")
            method = f"custom:{value}"
        else:
            raise ValidationError("请输入 1 至 4 之间的编号。")
        self.df = dp.handle_missing_values_fill(self.df, column, method)
        print(f"字段 '{column}' 缺失值填充完成（方式：{method}）。")
        self._record("缺失值填充", f"字段 {column}；方式 {method}")

    def _iqr_detect(self):
        column = self._ask_numeric_column("请输入要检测异常值的数值字段（名称或编号）: ")
        outliers = analysis.detect_outliers_iqr(self.df, column)
        print(f"IQR 方法检测到字段 '{column}' 的异常值 {len(outliers)} 条。")
        if not outliers.empty:
            self._show_df(outliers, "异常值记录（最多显示 20 条）：", 20)
        self._record("IQR异常值检测", f"字段 {column}；异常值 {len(outliers)} 条")

    def _zscore_normalize(self):
        column = self._ask_numeric_column("请输入要标准化的数值字段（名称或编号）: ")
        self.df = dp.normalize_zscore(self.df, column)
        new_column = column + dp.ZSCORE_SUFFIX
        print(f"已生成标准化列 '{new_column}'。")
        self._show_df(self.df[[column, new_column]], "标准化结果预览：", self.preview_rows)
        self._record("Z-score标准化", f"字段 {column} -> {new_column}")

    def _handle_outliers(self):
        column = self._ask_numeric_column("请输入要处理异常值的数值字段（名称或编号）: ")
        print("检测算法：1. IQR  2. Z-score")
        raw = read_input("请选择检测算法: ")
        if raw == "1":
            method = "iqr"
            threshold = 3.0
        elif raw == "2":
            method = "zscore"
            threshold = parse_float(read_input("请输入 Z-score 阈值（如 3）: "), "Z-score 阈值")
            if threshold <= 0:
                raise ValidationError("Z-score 阈值必须大于 0。")
        else:
            raise ValidationError("请输入 1 或 2。")
        print("处理方式：1. 标记（新增是否异常列）  2. 替换（以非异常值中位数替换）")
        raw = read_input("请选择处理方式: ")
        if raw == "1":
            handling = "mark"
        elif raw == "2":
            handling = "replace"
        else:
            raise ValidationError("请输入 1 或 2。")
        self.df = dp.handle_outliers(self.df, column, method, handling, threshold)
        print(f"字段 '{column}' 异常值处理完成（{method}，{handling}）。")
        self._record("异常值处理", f"字段 {column}；算法 {method}；方式 {handling}")

    # ------------------------------------------------------------ 统计分析

    def stats_menu(self):
        options = [
            "单字段描述性统计",
            "全部字段描述性统计",
            "数值字段频数分布表",
            "字段相关系数计算",
        ]
        actions = [
            self._describe_one,
            self._describe_all,
            self._frequency_distribution,
            self._correlation,
        ]
        return self._run_menu("统计分析", options, actions)

    def _print_stats(self, column, stats):
        print(f"\n字段 [{column}] 描述性统计：")
        if "quartiles" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数(Q1)", stats["quartiles"]["25%"]),
                ("75%分位数(Q3)", stats["quartiles"]["75%"]),
            ]
            for name, value in rows:
                print(f"  {name}: {value:.4f}")
        else:
            print(f"  唯一值个数: {stats['unique_count']}")
            print(f"  众数: {stats['mode']}")
            table = pd.DataFrame({"频数": stats["counts"], "频率": stats["frequencies"]})
            print(table.to_string())

    def _describe_one(self):
        self._require_data()
        column = self._ask_column("请输入要统计的字段（名称或编号）: ", self.df.columns)
        stats = analysis.get_descriptive_stats(self.df, column)
        self._print_stats(column, stats)
        self._record("描述性统计", f"字段 {column}: {stats}")

    def _describe_all(self):
        self._require_data()
        summary = []
        for column in self.df.columns:
            try:
                stats = analysis.get_descriptive_stats(self.df, str(column))
            except Exception as exc:
                print(f"字段 [{column}] 无法统计：{exc}")
                continue
            self._print_stats(str(column), stats)
            summary.append(f"字段 {column}: {stats}")
        self._record("全部字段描述性统计", "\n".join(summary) if summary else "无可统计字段")

    def _frequency_distribution(self):
        cols = self._numeric_columns()
        if not cols:
            raise ValidationError("当前数据没有数值型字段。")
        column = self._ask_column("请输入要分析的数值字段（名称或编号）: ", cols)
        print("分箱方式：")
        method = self._choose("分箱方式", BINNING_CHOICES)
        bins = parse_optional_int(read_input("分箱数量（默认 10）: "), 10, 1, 1000, "分箱数量")
        table = analysis.frequency_distribution(self.df, column, method, bins)
        self._show_df(table, f"字段 [{column}] 频数分布表：")
        self._record("频数分布", f"字段 {column}；方式 {method}；箱数 {bins}\n{table.to_string()}")

    def _correlation(self):
        cols = self._numeric_columns()
        if len(cols) < 2:
            raise ValidationError("相关系数计算至少需要两个数值型字段。")
        print("可选数值字段：")
        self._print_columns(cols)
        selected = parse_column_list(read_input("请输入参与计算的数值字段（至少两个，逗号分隔）: "), cols)
        if len(selected) < 2:
            raise ValidationError("请至少选择两个数值字段。")
        method = self._choose("相关系数方法", CORRELATION_CHOICES)
        matrix = analysis.correlation_matrix(self.df, selected, method)
        self._show_df(matrix, f"{method} 相关系数矩阵：")
        self._record("相关系数", f"方法 {method}\n{matrix.to_string()}")

    # ------------------------------------------------------------ 数据拆分与导出

    def export_menu(self):
        options = [
            "按分类字段拆分并导出为 Excel（工作表）",
            "导出当前数据为 Excel",
            "批量导出 CSV（当前数据或全部工作表）",
            "设置输出目录",
        ]
        actions = [
            self._split_export,
            self._export_current_excel,
            self._batch_csv,
            self._set_output_dir,
        ]
        return self._run_menu("数据拆分与导出", options, actions)

    def _ask_base_name(self, default):
        raw = read_input(f"输出文件名（不含扩展名，默认 {default}）: ")
        return exporter.safe_filename(raw or default)

    def _ask_apply_rules(self):
        return parse_yes_no(read_input("是否应用已配置的格式化规则？(y/n，默认n): "), default=False)

    def _split_export(self):
        self._require_data()
        field_name = self._ask_column("请输入拆分字段（名称或编号）: ", self.df.columns)
        distinct = int(self.df[field_name].nunique(dropna=True))
        if distinct == 0:
            raise ValidationError(f"字段 '{field_name}' 没有有效取值。")
        if distinct > 100:
            raise ValidationError(f"字段 '{field_name}' 取值过多（{distinct} 个），不适合作为拆分字段。")
        apply_rules = self._ask_apply_rules()
        parts, name_map = exporter.split_by_field(
            self.df, exporter.SplitRule(field_name, legal_sheet_name_check=True))
        changed = {k: v for k, v in name_map.items() if k != v}
        if changed:
            print("以下取值已转换为合法工作表名：")
            for original, name in changed.items():
                print(f"  {original} -> {name}")
        base = self._ask_base_name(f"{self.current_sheet or '数据'}_按{field_name}拆分")
        path = os.path.join(self.output_dir, base + ".xlsx")
        info = exporter.export_frames_to_excel(parts, path, self.rule, apply_rules)
        print(f"已导出 {len(parts)} 个工作表到：{info.filePath}")
        self._record("拆分导出Excel", f"字段 {field_name}；工作表 {', '.join(parts.keys())}；文件 {info.filePath}")

    def _export_current_excel(self):
        self._require_data()
        apply_rules = self._ask_apply_rules()
        sheet_name = exporter.make_legal_sheet_name(self.current_sheet or "数据", set())
        base = self._ask_base_name(sheet_name)
        path = os.path.join(self.output_dir, base + ".xlsx")
        info = exporter.export_frames_to_excel({sheet_name: self.df}, path, self.rule, apply_rules)
        print(f"已导出到：{info.filePath}")
        self._record("导出Excel", f"文件 {info.filePath}")

    def _batch_csv(self):
        self._require_data()
        print("导出范围：1. 当前工作数据  2. 全部原始工作表")
        scope = read_input("请选择导出范围: ")
        if scope == "1":
            frames = {"当前数据": self.df}
        elif scope == "2":
            frames = {name: df for name, df in self.sheets.items()}
        else:
            raise ValidationError("请输入 1 或 2。")
        delimiter = self._choose("CSV 分隔符", CSV_DELIMITERS)
        raw_encoding = read_input("文件编码（默认 utf-8-sig）: ")
        encoding = validate_encoding(raw_encoding or "utf-8-sig")
        apply_rules = self._ask_apply_rules()
        base = self._ask_base_name(self.current_sheet or "数据")
        outputs = exporter.export_frames_to_csv(
            frames, self.output_dir, base, delimiter, encoding, self.rule, apply_rules)
        for output in outputs:
            print(f"已导出：{output.filePath}")
        self._record("批量导出CSV", "\n".join(o.filePath for o in outputs))

    def _set_output_dir(self):
        raw = read_input(f"请输入输出目录（当前 {self.output_dir}）: ")
        if raw:
            self.output_dir = os.path.abspath(raw.strip('"'))
        print(f"输出目录：{self.output_dir}")

    # ------------------------------------------------------------ 操作历史

    def history_menu(self):
        options = [
            "查看历史记录",
            "保存历史记录到文件",
            "从文件加载历史记录",
            "清空历史记录",
        ]
        actions = [
            self._view_history,
            self._save_history,
            self._load_history,
            self._clear_history,
        ]
        return self._run_menu("操作历史记录", options, actions)

    def _view_history(self):
        limit_raw = read_input("显示最近多少条（直接回车显示全部）: ")
        limit = parse_optional_int(limit_raw, None, 1, 100000, "显示条数")
        print(self.history.display(limit))

    def _save_history(self):
        default = os.path.join(self.output_dir, "history.json")
        raw = read_input(f"保存路径（默认 {default}）: ")
        path = os.path.abspath(raw.strip('"')) if raw else default
        saved = self.history.save(path)
        print(f"历史记录已保存到：{saved}")

    def _load_history(self):
        path = validate_json_file_path(read_input("请输入历史记录文件路径(.json): "))
        count = self.history.load(path)
        print(f"已加载 {count} 条历史记录。")

    def _clear_history(self):
        if parse_yes_no(read_input("确认清空全部历史记录？(y/n，默认n): "), default=False):
            self.history.clear()
            print("历史记录已清空。")
        else:
            print("已取消清空操作。")
