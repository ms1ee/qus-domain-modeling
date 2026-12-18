"""交互式命令行应用：主菜单、功能子菜单与状态管理。"""
import os

import analysis
import cli_utils as cu
import data_io
import data_processor as dp
import exporter
from session import Session

MAIN_MENU_ITEMS = [
    ("1", "数据导入"),
    ("2", "数据格式操作"),
    ("3", "数据内容清洗"),
    ("4", "统计分析"),
    ("5", "数据拆分与导出"),
    ("6", "操作历史"),
    ("0", "退出程序"),
]
MAIN_LABELS = dict(MAIN_MENU_ITEMS)
ENCODING_OPTIONS = [
    ("utf-8-sig", "UTF-8 (带BOM，适合Excel直接打开)"),
    ("utf-8", "UTF-8"),
    ("gbk", "GBK"),
]
SEPARATOR_OPTIONS = [(",", "逗号"), (";", "分号"), ("\t", "制表符")]


class App:
    def __init__(self, base_dir):
        self.session = Session(base_dir)
        self.handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_analysis,
            "5": self.menu_export,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------------
    # 主循环与通用工具
    # ------------------------------------------------------------------
    def run(self):
        print("=" * 50)
        print("欢迎使用命令行数据预处理与分析工具")
        print("=" * 50)
        print("提示: 子菜单中输入 /m 返回主菜单，/1~/6 直接切换功能，/q 退出程序。")
        pending = None
        while True:
            try:
                if pending is None:
                    self._show_main_menu()
                    choice = cu.read_input("请输入功能编号: ")
                    if choice == "0":
                        break
                else:
                    choice = pending
                    pending = None
                handler = self.handlers.get(choice)
                if handler is None:
                    cu.print_error("无效的功能编号，请重新输入。")
                    continue
                self.session.current_function = MAIN_LABELS[choice]
                handler()
                self.session.current_function = "main"
            except cu.SwitchRequest as req:
                pending = None if req.target == "main" else req.target
            except cu.ExitRequest:
                break
            except (EOFError, KeyboardInterrupt):
                print()
                break
        print("程序已退出，感谢使用。")

    def _show_main_menu(self):
        print("\n===== 主菜单 =====")
        for code, label in MAIN_MENU_ITEMS:
            print(f"  {code}. {label}")
        s = self.session
        if s.df is not None:
            print(f"[当前] 工作表: {s.current_sheet}  记录数: {len(s.df)}  字段数: {len(s.df.columns)}")
        else:
            print("[当前] 尚未导入数据")

    def _sub_menu(self, title, items):
        codes = {code for code, _ in items}
        while True:
            print(f"\n===== {title} =====")
            for code, label in items:
                print(f"  {code}. {label}")
            raw = cu.read_input("请输入编号: ")
            if raw in codes:
                return raw
            cu.print_error("无效的编号，请重新输入。")

    def _run_action(self, action):
        try:
            action()
        except (cu.SwitchRequest, cu.ExitRequest, EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            cu.print_error(f"操作失败: {exc}")

    def _require_df(self):
        if self.session.df is None:
            raise ValueError("尚未导入数据，请先在“数据导入”中打开并加载工作表。")
        return self.session.df

    def _ensure_workbook(self):
        if not self.session.workbook_path:
            raise ValueError("尚未打开Excel文件，请先执行“打开Excel文件”。")

    def _select_column(self, df, prompt, numeric_only=False):
        columns = [c for c in df.columns if (not numeric_only or analysis.is_numeric_column(df[c]))]
        if not columns:
            raise ValueError("当前数据没有符合条件的字段。")
        return cu.prompt_select_items(prompt, columns)[0]

    def _commit(self, df, operation, summary=""):
        self.session.df = df
        text = summary or f"{len(df)}行×{len(df.columns)}列"
        self.session.add_history(operation, summary=text)
        print(f"操作完成，当前数据: {len(df)} 行 × {len(df.columns)} 列")
        print(df.head(5).to_string(index=False))

    def _record_result(self, operation, result_type, content):
        print(content)
        path = ""
        if cu.prompt_yes_no("是否将本次结果保存到文件?", default=False):
            path = self.session.save_result(result_type, content)
            cu.print_info(f"结果已保存至: {path}")
        summary = content.splitlines()[0] if content else ""
        self.session.add_history(operation, result_type, path, summary)

    # ------------------------------------------------------------------
    # 1. 数据导入
    # ------------------------------------------------------------------
    def menu_import(self):
        items = [
            ("1", "打开Excel文件"),
            ("2", "选择单个工作表"),
            ("3", "批量导入多个工作表"),
            ("4", "查看数据元数据"),
            ("5", "数据预览"),
            ("6", "恢复为原始导入数据"),
            ("0", "返回主菜单"),
        ]
        actions = {
            "1": self._open_workbook,
            "2": self._select_sheet,
            "3": self._batch_import,
            "4": self._show_metadata,
            "5": self._preview,
            "6": self._restore_original,
        }
        while True:
            choice = self._sub_menu("数据导入", items)
            if choice == "0":
                return
            self._run_action(actions[choice])

    def _open_workbook(self):
        path = cu.prompt_path("请输入Excel文件路径(.xlsx/.xls): ", extensions=(".xlsx", ".xls"))
        sheets = data_io.list_sheet_names(path)
        if not sheets:
            raise data_io.DataImportError("该文件中没有工作表。")
        s = self.session
        s.workbook_path = path
        s.sheet_names = sheets
        s.datasets = {}
        s.df = None
        s.original_df = None
        s.current_sheet = None
        s.format_rules = []
        print(f"已识别 {len(sheets)} 个工作表:")
        for index, name in enumerate(sheets, 1):
            print(f"  {index}. {name}")
        s.add_history("打开Excel文件", summary=os.path.basename(path))
        self._select_sheet()

    def _select_sheet(self):
        self._ensure_workbook()
        name = cu.prompt_select_items("请输入要加载的工作表编号或名称: ",
                                      self.session.sheet_names)[0]
        self._load_sheets([name])

    def _batch_import(self):
        self._ensure_workbook()
        names = cu.prompt_select_items("请输入要批量导入的工作表编号(多个用逗号分隔): ",
                                       self.session.sheet_names, multi=True)
        self._load_sheets(names)

    def _load_sheets(self, names):
        s = self.session
        for name in names:
            df = data_io.read_worksheet(s.workbook_path, name)
            s.datasets[name] = df
            print(f"已导入工作表“{name}”: {len(df)} 行 × {len(df.columns)} 列")
        s.current_sheet = names[0]
        s.df = s.datasets[names[0]].copy()
        s.original_df = s.df.copy()
        s.format_rules = []
        s.add_history("导入工作表", summary=",".join(names))
        print(f"当前工作表已切换为“{names[0]}”。")

    def _show_metadata(self):
        df = self._require_df()
        print(f"当前工作表: {self.session.current_sheet}  记录数: {len(df)}  字段数: {len(df.columns)}")
        print(f"{'字段名':<20}{'数据类型':<10}{'缺失率':<10}")
        for meta in data_io.build_metadata(df):
            label = data_io.DTYPE_LABELS.get(meta["dataType"], meta["dataType"])
            print(f"{str(meta['name'])[:18]:<20}{label:<10}{meta['missingRate'] * 100:.2f}%")

    def _preview(self):
        df = self._require_df()
        n = cu.prompt_int("请输入预览行数(1-200，默认10): ", 1, 200, default=10)
        print(data_io.preview_rows(df, n).to_string(index=False))

    def _restore_original(self):
        s = self.session
        if s.original_df is None:
            raise ValueError("尚未导入数据，无法恢复。")
        s.df = s.original_df.copy()
        s.format_rules = []
        s.add_history("恢复原始数据", summary=s.current_sheet or "")
        print("已恢复为原始导入数据，已清空待应用的格式化规则。")

    # ------------------------------------------------------------------
    # 2. 数据格式操作
    # ------------------------------------------------------------------
    def menu_format(self):
        items = [
            ("1", "行转列（多行聚合为列）"),
            ("2", "列转行（单元格拆分为多行）"),
            ("3", "枚举值替换（映射表）"),
            ("4", "数值格式化"),
            ("5", "日期标准化"),
            ("6", "字符串处理"),
            ("7", "查看已配置的格式化规则"),
            ("8", "应用已配置规则到当前数据"),
            ("9", "清空已配置的格式化规则"),
            ("0", "返回主菜单"),
        ]
        actions = {
            "1": self._row_to_column,
            "2": self._column_to_row,
            "3": self._format_enum,
            "4": self._format_numeric,
            "5": self._format_date,
            "6": self._format_string,
            "7": self._view_rules,
            "8": self._apply_rules,
            "9": self._clear_rules,
        }
        while True:
            choice = self._sub_menu("数据格式操作", items)
            if choice == "0":
                return
            self._run_action(actions[choice])

    def _row_to_column(self):
        df = self._require_df()
        key = self._select_column(df, "请选择聚合键字段编号或名称: ")
        others = [c for c in df.columns if c != key]
        if not others:
            raise ValueError("除聚合键外没有可用的值字段。")
        values = cu.prompt_select_items("请选择需要合并的值字段(可多选，逗号分隔): ", others, multi=True)
        connector = cu.prompt_text("请输入中间连接符(直接回车默认为\", \"): ", allow_empty=True, default=", ")
        prefix = cu.prompt_text("请输入前缀文本(可留空): ", allow_empty=True)
        suffix = cu.prompt_text("请输入后缀文本(可留空): ", allow_empty=True)
        result = dp.row_to_column(df, key, values, connector, prefix, suffix)
        self._commit(result, "行转列")

    def _column_to_row(self):
        df = self._require_df()
        column = self._select_column(df, "请选择需要拆分的字段编号或名称: ")
        delimiter_options = [("auto", "自动识别")] + [(sym, label) for sym, label in dp.DELIMITERS.items()]
        choice = cu.prompt_choice("请选择分隔符:", delimiter_options, default="auto")
        delimiter = None if choice == "auto" else choice
        quote_mode = cu.prompt_choice("请选择文本限定模式:", list(dp.QUOTE_MODES.items()), default="none")
        quote_char = '"'
        if quote_mode != "none":
            quote_char = cu.prompt_text("请输入文本限定符(单个字符，默认为双引号): ", default='"')
        result = dp.column_to_row(df, column, delimiter, quote_mode, quote_char)
        self._commit(result, "列转行", summary=f"{len(df)}行 → {len(result)}行")

    def _add_rule(self, rule):
        df = self._require_df()
        preview = dp.apply_formatting_rules(df.head(5), [rule])
        print("规则预览（前5行）:")
        print(preview.to_string(index=False))
        self.session.format_rules.append(rule)
        cu.print_info(f"已添加规则: {dp.describe_rule(rule)}。尚未写入数据，可通过菜单8应用。")

    def _format_enum(self):
        df = self._require_df()
        column = self._select_column(df, "请选择需要替换枚举值的字段编号或名称: ")
        path = cu.prompt_path("请输入映射文件路径(csv/xlsx，首行为表头，第一列原值，第二列替换值): ",
                              extensions=(".csv", ".xlsx", ".xls"))
        mapping = dp.load_mapping_table(path)
        self._add_rule({"ruleType": "enum_mapping", "column": column,
                        "params": {"mapping": mapping, "source": path}})

    def _format_numeric(self):
        df = self._require_df()
        column = self._select_column(df, "请选择数值字段编号或名称: ", numeric_only=True)
        decimals = cu.prompt_int("请输入小数位数(0-10，默认2): ", 0, 10, default=2)
        mode = cu.prompt_choice("请选择数值格式:", list(dp.NUMERIC_FORMATS.items()), default="fixed")
        self._add_rule({"ruleType": "numeric", "column": column,
                        "params": {"decimals": decimals, "mode": mode}})

    def _format_date(self):
        df = self._require_df()
        column = self._select_column(df, "请选择日期字段编号或名称: ")
        choice = cu.prompt_choice("请选择日期格式:", [
            ("ISO", "ISO 8601 日期 (YYYY-MM-DD)"),
            ("ISO_DATETIME", "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)"),
            ("custom", "自定义格式"),
        ], default="ISO")
        if choice == "custom":
            pattern = cu.prompt_text("请输入strftime格式(如 %Y/%m/%d): ")
        else:
            pattern = choice
        dp.resolve_date_pattern(pattern)
        self._add_rule({"ruleType": "date", "column": column, "params": {"pattern": pattern}})

    def _format_string(self):
        df = self._require_df()
        column = self._select_column(df, "请选择字符串字段编号或名称: ")
        mode = cu.prompt_choice("请选择字符串处理方式:", list(dp.STRING_MODES.items()))
        self._add_rule({"ruleType": "string", "column": column, "params": {"mode": mode}})

    def _view_rules(self):
        rules = self.session.format_rules
        if not rules:
            print("暂无已配置的格式化规则。")
            return
        for index, rule in enumerate(rules, 1):
            print(f"  {index}. {dp.describe_rule(rule)}")

    def _apply_rules(self):
        rules = list(self.session.format_rules)
        if not rules:
            raise ValueError("当前没有已配置的格式化规则。")
        df = self._require_df()
        result = dp.apply_formatting_rules(df, rules)
        self.session.format_rules = []
        self._commit(result, "应用格式化规则", summary=f"应用{len(rules)}条规则")

    def _clear_rules(self):
        self.session.format_rules = []
        print("已清空所有待应用的格式化规则。")

    # ------------------------------------------------------------------
    # 3. 数据内容清洗
    # ------------------------------------------------------------------
    def menu_clean(self):
        items = [
            ("1", "缺失值统计（按字段与记录）"),
            ("2", "删除缺失值记录"),
            ("3", "填充缺失值"),
            ("4", "IQR异常值检测"),
            ("5", "Z-score标准化与异常标记"),
            ("6", "异常值处理（标记/替换/删除）"),
            ("0", "返回主菜单"),
        ]
        actions = {
            "1": self._missing_stats,
            "2": self._delete_missing,
            "3": self._fill_missing,
            "4": self._iqr_outliers,
            "5": self._zscore,
            "6": self._handle_outliers,
        }
        while True:
            choice = self._sub_menu("数据内容清洗", items)
            if choice == "0":
                return
            self._run_action(actions[choice])

    def _missing_stats(self):
        df = self._require_df()
        stats = dp.missing_value_statistics(df)
        print("按字段统计:")
        print(stats["by_field"].to_string(index=False))
        record = stats["by_record"]
        print("按记录统计:")
        print(f"  总记录数: {record['总记录数']}")
        print(f"  含缺失值记录数: {record['含缺失值记录数']}")
        print(f"  缺失记录占比: {record['缺失记录占比'] * 100:.2f}%")
        self.session.add_history("缺失值统计", summary=f"含缺失记录{record['含缺失值记录数']}条")

    def _delete_missing(self):
        df = self._require_df()
        columns = cu.prompt_select_items(
            "请选择参与判断的字段(逗号分隔，直接回车表示全部字段): ",
            df.columns.tolist(), multi=True, allow_empty=True)
        how = cu.prompt_choice("删除规则:", [
            ("any", "任一字段缺失即删除该记录"),
            ("all", "所有字段均缺失才删除该记录"),
        ], default="any")
        result = dp.delete_missing_rows(df, columns or None, how)
        removed = len(df) - len(result)
        self._commit(result, "删除缺失值", summary=f"删除{removed}条记录")

    def _fill_missing(self):
        df = self._require_df()
        column = self._select_column(df, "请选择需要填充的字段编号或名称: ")
        method = cu.prompt_choice("请选择填充方式:", [
            ("mean", "均值（仅数值型）"),
            ("median", "中位数（仅数值型）"),
            ("mode", "众数"),
            ("zero", "0（仅数值型）"),
            ("ffill", "前向填充"),
            ("bfill", "后向填充"),
            ("constant", "自定义常量"),
            ("auto", "自动选择（数值型用中位数，其他用众数）"),
        ], default="auto")
        if method == "auto":
            method = "median" if analysis.is_numeric_column(df[column]) else "mode"
        before = int(df[column].isna().sum())
        if method == "constant":
            value = cu.prompt_text("请输入填充常量: ")
            result = dp.fill_missing_with_constant(df, column, value)
        else:
            result = dp.handle_missing_values_fill(df, column, method)
        after = int(result[column].isna().sum())
        self._commit(result, "填充缺失值",
                     summary=f"字段{column}: 缺失{before}→{after}")

    def _iqr_outliers(self):
        df = self._require_df()
        column = self._select_column(df, "请选择数值字段编号或名称: ", numeric_only=True)
        lower, upper, q1, q3 = analysis.compute_iqr_bounds(df[column])
        outliers = analysis.detect_outliers_iqr(df, column)
        ratio = len(outliers) / len(df) * 100 if len(df) else 0.0
        lines = [
            f"字段: {column}",
            f"Q1={q1:.4f}, Q3={q3:.4f}, 下界={lower:.4f}, 上界={upper:.4f}",
            f"检测到异常值 {len(outliers)} 条 (占比 {ratio:.2f}%)",
        ]
        if not outliers.empty:
            lines.append(outliers.head(50).to_string())
        self._record_result("IQR异常值检测", "IQR异常值", "\n".join(lines))

    def _zscore(self):
        df = self._require_df()
        column = self._select_column(df, "请选择数值字段编号或名称: ", numeric_only=True)
        threshold = cu.prompt_float("请输入Z-score阈值(默认3.0): ", min_value=0.1, default=3.0)
        result = analysis.zscore_normalize(df, column, threshold)
        flag_column = f"{column}_zscore_outlier"
        count = int(result[flag_column].sum())
        print(f"Z-score阈值 {threshold}，异常记录 {count} 条（标记列: {flag_column}）")
        if cu.prompt_yes_no("是否将标准化结果写入当前数据?", default=True):
            self._commit(result, "Z-score标准化", summary=f"字段{column}，异常{count}条")

    def _handle_outliers(self):
        df = self._require_df()
        column = self._select_column(df, "请选择数值字段编号或名称: ", numeric_only=True)
        handling = cu.prompt_choice("请选择异常值处理方式:", [
            ("mark", "标记异常值（新增标记列）"),
            ("clip", "替换为IQR边界值"),
            ("remove", "删除异常值所在记录"),
        ], default="mark")
        result = dp.handle_outliers(df, column, handling)
        self._commit(result, "异常值处理", summary=f"字段{column}，方式{handling}")

    # ------------------------------------------------------------------
    # 4. 统计分析
    # ------------------------------------------------------------------
    def menu_analysis(self):
        items = [
            ("1", "描述性统计"),
            ("2", "频数分布表（等宽/等频分箱）"),
            ("3", "相关系数分析"),
            ("0", "返回主菜单"),
        ]
        actions = {
            "1": self._descriptive,
            "2": self._frequency,
            "3": self._correlation,
        }
        while True:
            choice = self._sub_menu("统计分析", items)
            if choice == "0":
                return
            self._run_action(actions[choice])

    def _describe_text(self, column, stats):
        lines = [f"字段: {column}"]
        if "mean" in stats:
            lines += [
                f"均值: {stats['mean']:.4f}",
                f"中位数: {stats['median']:.4f}",
                f"标准差(样本): {stats['std']:.4f}",
                f"极差: {stats['range']:.4f}",
                f"四分位数: 25% = {stats['quartiles']['25%']:.4f}, 75% = {stats['quartiles']['75%']:.4f}",
            ]
        else:
            lines.append(f"唯一值数量: {stats['unique_count']}")
            lines.append(f"众数: {', '.join(stats['mode'])}")
            lines.append("频数统计:")
            for value, count in stats["counts"].items():
                rate = stats["frequencies"][value] * 100
                lines.append(f"  {value}: 频数={count}, 频率={rate:.2f}%")
        return "\n".join(lines)

    def _descriptive(self):
        df = self._require_df()
        column = self._select_column(df, "请选择字段编号或名称: ")
        stats = analysis.get_descriptive_stats(df, column)
        self._record_result("描述性统计", "描述性统计", self._describe_text(column, stats))

    def _frequency(self):
        df = self._require_df()
        column = self._select_column(df, "请选择数值字段编号或名称: ", numeric_only=True)
        method = cu.prompt_choice("请选择分箱方式:", [
            ("equal_width", "等宽分箱"),
            ("equal_frequency", "等频分箱"),
        ], default="equal_width")
        bins = cu.prompt_int("请输入分箱数(2-100，默认10): ", 2, 100, default=10)
        table = analysis.frequency_distribution(df, column, method, bins)
        content = f"字段: {column} ({method}, {bins}箱)\n" + table.to_string(index=False)
        self._record_result("频数分布", "频数分布表", content)

    def _correlation(self):
        df = self._require_df()
        numeric = [c for c in df.columns if analysis.is_numeric_column(df[c])]
        if len(numeric) < 2:
            raise ValueError("数值型字段不足2个，无法进行相关性分析。")
        columns = cu.prompt_select_items("请选择参与分析的数值字段(至少2个，逗号分隔): ",
                                         numeric, multi=True)
        if len(columns) < 2:
            raise ValueError("至少需要选择2个数值字段。")
        method = cu.prompt_choice("请选择相关系数方法:", [
            ("pearson", "Pearson"),
            ("spearman", "Spearman"),
        ], default="pearson")
        matrix = analysis.correlation_matrix(df, columns, method)
        content = f"相关系数矩阵 ({method})\n" + matrix.round(4).to_string()
        self._record_result("相关系数", "相关系数矩阵", content)

    # ------------------------------------------------------------------
    # 5. 数据拆分与导出
    # ------------------------------------------------------------------
    def menu_export(self):
        items = [
            ("1", "按字段拆分并导出Excel（每类一个文件，工作表名为类别值）"),
            ("2", "批量导出CSV"),
            ("0", "返回主菜单"),
        ]
        actions = {
            "1": self._export_excel,
            "2": self._export_csv,
        }
        while True:
            choice = self._sub_menu("数据拆分与导出", items)
            if choice == "0":
                return
            self._run_action(actions[choice])

    def _export_formatter(self):
        rules = list(self.session.format_rules)
        if rules and cu.prompt_yes_no("是否应用已配置的格式化规则到导出数据?", default=True):
            return lambda data: dp.apply_formatting_rules(data, rules)
        return None

    def _export_excel(self):
        df = self._require_df()
        field = self._select_column(df, "请选择拆分字段编号或名称: ")
        formatter = self._export_formatter()
        groups = exporter.split_by_field(df, field)
        print(f"按字段“{field}”拆分为 {len(groups)} 个类别:")
        for name, part in groups.items():
            print(f"  {name}: {len(part)} 条")
        default_dir = os.path.join(self.session.output_dir, "split_excel")
        out_dir = cu.prompt_text(f"请输入输出目录(默认 {default_dir}): ",
                                 allow_empty=True, default=default_dir)
        files = exporter.export_excel(groups, out_dir, formatter=formatter)
        self._print_export_result(files)
        self.session.add_history("拆分导出Excel", "ExportFile", out_dir,
                                 summary=f"{len(files)}个文件")

    def _export_csv(self):
        df = self._require_df()
        mode = cu.prompt_choice("请选择导出方式:", [
            ("split", "按字段拆分后分别导出"),
            ("whole", "导出全部数据为单个文件"),
        ], default="split")
        if mode == "split":
            field = self._select_column(df, "请选择拆分字段编号或名称: ")
            groups = exporter.split_by_field(df, field)
        else:
            groups = {"导出数据": df}
        formatter = self._export_formatter()
        encoding = cu.prompt_choice("请选择编码:", ENCODING_OPTIONS, default="utf-8-sig")
        separator = cu.prompt_choice("请选择分隔符:", SEPARATOR_OPTIONS, default=",")
        include_header = cu.prompt_yes_no("是否包含表头?", default=True)
        default_dir = os.path.join(self.session.output_dir, "csv")
        out_dir = cu.prompt_text(f"请输入输出目录(默认 {default_dir}): ",
                                 allow_empty=True, default=default_dir)
        files = exporter.export_csv(groups, out_dir, encoding, separator,
                                    include_header, formatter)
        self._print_export_result(files)
        self.session.add_history("批量导出CSV", "ExportFile", out_dir,
                                 summary=f"{len(files)}个文件")

    def _print_export_result(self, files):
        print(f"导出完成，共 {len(files)} 个文件:")
        for record in files:
            print(f"  {record['fileName']} -> {record['outputPath']}")

    # ------------------------------------------------------------------
    # 6. 操作历史
    # ------------------------------------------------------------------
    def menu_history(self):
        items = [
            ("1", "查看本次会话操作历史"),
            ("2", "查看历史记录对应的结果内容"),
            ("3", "加载历史记录文件"),
            ("4", "打开已保存的结果文件"),
            ("0", "返回主菜单"),
        ]
        actions = {
            "1": self._view_history,
            "2": self._view_history_result,
            "3": self._load_history_file,
            "4": self._open_result_file,
        }
        while True:
            choice = self._sub_menu("操作历史", items)
            if choice == "0":
                return
            self._run_action(actions[choice])

    def _print_records(self, records):
        if not records:
            print("暂无历史记录。")
            return
        print(f"{'编号':<6}{'时间':<22}{'操作':<16}{'结果类型':<14}{'摘要'}")
        for index, rec in enumerate(records, 1):
            print(f"{index:<6}{str(rec.get('timestamp', '')):<22}"
                  f"{str(rec.get('operationName', '')):<16}"
                  f"{str(rec.get('resultType', '')):<14}{rec.get('summary', '')}")

    def _view_history(self):
        self._print_records(self.session.history)

    def _view_history_result(self):
        records = [r for r in self.session.history if r.get("savedPath")]
        if not records:
            raise ValueError("暂无已保存结果的历史记录。")
        self._print_records(records)
        index = cu.prompt_int("请输入要查看的记录编号: ", 1, len(records))
        record = records[index - 1]
        content = Session.read_result(record["savedPath"])
        print(f"----- 结果: {record['savedPath']} -----")
        print(content)

    def _load_history_file(self):
        path = cu.prompt_path("请输入历史记录文件路径(.json): ", extensions=(".json",))
        records = self.session.load_history_file(path)
        print(f"已加载 {len(records)} 条历史记录:")
        self._print_records(records)

    def _open_result_file(self):
        path = cu.prompt_path("请输入结果文件路径(.txt): ", extensions=(".txt",))
        print(Session.read_result(path))
