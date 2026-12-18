"""Interactive command-line interface (all prompts and errors in Chinese)."""
import pandas as pd

import analysis
import data_io
import data_processor as dp
import export
import utils
from history import OperationHistory
from models import FormattingRule

GROUP_TITLES = {
    "1": "数据导入",
    "2": "数据格式操作",
    "3": "数据内容清洗",
    "4": "统计分析",
    "5": "数据拆分与导出",
    "6": "操作历史",
}

TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}

DELIMITER_OPTIONS = [("auto", "自动识别"), (",", "逗号"), (";", "分号"), (" ", "空格"), ("\t", "制表符")]
NUMBER_FORMAT_OPTIONS = [("fixed", "普通小数"), ("percent", "百分比"), ("scientific", "科学计数法")]
DATE_OPTIONS = [("iso", "ISO 8601 日期格式 (YYYY-MM-DD)"), ("custom", "自定义日期格式")]


class CommandLineApp:
    """Main application controller."""

    def __init__(self):
        self.history = OperationHistory()
        self.data_file = None
        self.sheets: dict = {}
        self.sheet_name = None
        self.df = None
        self.handlers = {
            "1": self._group_import,
            "2": self._group_format,
            "3": self._group_clean,
            "4": self._group_stats,
            "5": self._group_export,
            "6": self._group_history,
        }

    # ------------------------------------------------------------------ core loop
    def run(self):
        print("=" * 50)
        print("  命令行数据预处理与分析工具")
        print("=" * 50)
        pending = None
        while True:
            try:
                if pending is None:
                    print("\n主菜单：")
                    for key, title in GROUP_TITLES.items():
                        print(f"  {key}. {title}")
                    print("  0. 退出程序")
                    choice = utils.input_text("请输入功能编号")
                    if choice == "0":
                        print("感谢使用，再见！")
                        break
                    if choice not in GROUP_TITLES:
                        print("无效的功能编号，请重新输入。")
                        continue
                    pending = choice
                pending = self.handlers[pending]()
            except (KeyboardInterrupt, EOFError):
                print("\n程序已退出。")
                break

    def _submenu(self, title, actions):
        """Run a sub-menu. actions: list of (key, label, callable).
        Returns None to go back to the main menu, or a group key to switch directly."""
        table = {key: func for key, _, func in actions}
        while True:
            print(f"\n--- {title} ---")
            for key, label, _ in actions:
                print(f"  {key}. {label}")
            print("  0. 返回主菜单")
            print("  #编号. 直接切换到其他主菜单功能（例如输入 #3）")
            raw = utils.input_text("请输入操作编号").replace(" ", "")
            if raw == "0":
                return None
            if raw.startswith("#"):
                target = raw[1:]
                if target in GROUP_TITLES:
                    return target
                print("无效的功能编号，请重新输入。")
                continue
            if raw not in table:
                print("无效的操作编号，请重新输入。")
                continue
            try:
                table[raw]()
            except Exception as exc:  # keep the program running on operation errors
                print(f"操作失败：{exc}")

    def _require_data(self) -> pd.DataFrame:
        if self.df is None:
            raise ValueError("尚未导入数据，请先执行“数据导入”。")
        return self.df

    def _set_df(self, new_df, op_name, summary):
        self.df = new_df
        self.history.add(op_name, summary, new_df)
        print(f"操作完成，当前数据：{len(new_df)} 行 × {new_df.shape[1]} 列。")

    # ------------------------------------------------------------------ group 1
    def _group_import(self):
        return self._submenu("数据导入", [
            ("1", "导入Excel文件（选择工作表）", self._import_file),
            ("2", "查看数据元数据", self._show_metadata),
            ("3", "数据预览", self._preview),
            ("4", "切换工作表", self._switch_sheet),
        ])

    def _import_file(self):
        path = utils.input_existing_file("请输入Excel文件路径", extensions=data_io.SUPPORTED_EXTENSIONS)
        info = data_io.open_data_file(path)
        print(f"文件格式：{info.file_format}，工作表数量：{info.sheet_count}")
        for i, name in enumerate(info.sheet_names, 1):
            print(f"  {i}. {name}")
        mode = utils.input_choice("请选择导入方式", [("single", "导入单个工作表"),
                                                     ("multi", "批量导入多个工作表")])
        if mode == "single":
            idx = utils.input_int("请输入工作表编号", min_value=1, max_value=info.sheet_count)
            selected = [info.sheet_names[idx - 1]]
        else:
            selected = self._pick_sheets(info.sheet_names)
        sheets = data_io.read_sheets(info.file_path, selected)
        self.data_file = info
        self.sheets = sheets
        self.sheet_name = selected[0]
        self.df = sheets[selected[0]].copy()
        print(f"已导入工作表：{', '.join(selected)}；当前工作表：{self.sheet_name}")

    def _pick_sheets(self, names):
        while True:
            raw = utils.input_text("请输入工作表编号（多个用逗号分隔，输入 all 表示全部）")
            if raw.lower() == "all":
                return list(names)
            parts = [p.strip() for p in raw.split(",") if p.strip()]
            if parts and all(p.isdigit() and 1 <= int(p) <= len(names) for p in parts):
                chosen = []
                for p in parts:
                    name = names[int(p) - 1]
                    if name not in chosen:
                        chosen.append(name)
                return chosen
            print("工作表编号无效，请重新输入。")

    def _show_metadata(self):
        df = self._require_data()
        meta = data_io.get_field_metadata(df)
        table = pd.DataFrame([{
            "字段名": m.name,
            "数据类型": TYPE_LABELS.get(m.data_type, m.data_type),
            "缺失比例": f"{m.missing_proportion:.2%}",
        } for m in meta])
        print(f"工作表：{self.sheet_name}  记录数：{len(df)}  字段数：{df.shape[1]}")
        print(table.to_string(index=False))

    def _preview(self):
        df = self._require_data()
        n = utils.input_int("请输入预览行数", default=10, min_value=1, max_value=1000)
        print(dp.preview_text(df, n) if hasattr(dp, "preview_text") else df.head(n).to_string())

    def _switch_sheet(self):
        if len(self.sheets) <= 1:
            raise ValueError("当前仅加载了一个工作表，无需切换。")
        names = list(self.sheets.keys())
        options = [(n, n) for n in names]
        name = utils.input_choice("请选择要切换到的工作表", options)
        self.sheets[self.sheet_name] = self.df
        self.sheet_name = name
        self.df = self.sheets[name]
        print(f"当前工作表：{name}")

    # ------------------------------------------------------------------ group 2
    def _group_format(self):
        return self._submenu("数据格式操作", [
            ("1", "行转列（按关键字段聚合）", self._row_to_column),
            ("2", "列转行（按分隔符拆分）", self._column_to_row),
            ("3", "枚举值替换（映射表）", self._replace_enum),
            ("4", "数值格式化", self._format_numeric),
            ("5", "日期标准化", self._standardize_date),
            ("6", "字符串处理", self._process_string),
        ])

    def _row_to_column(self):
        df = self._require_data()
        key = utils.pick_column(df, "请选择聚合关键字段")
        value = utils.pick_column(df, "请选择值字段")
        connector = utils.input_text("请输入中间连接符", default=", ", keep_spaces=True)
        prefix = utils.input_text("请输入前缀文本（直接回车跳过）", default="", keep_spaces=True)
        suffix = utils.input_text("请输入后缀文本（直接回车跳过）", default="", keep_spaces=True)
        qualifier = utils.input_choice("请选择文本标记模式", list(dp.QUALIFIER_MODES.items()))
        result = dp.row_to_column(df, key, value, connector, prefix, suffix, qualifier)
        self._set_df(result, "行转列", f"关键字段={key}, 值字段={value}")

    def _column_to_row(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择要拆分的字段")
        choice = utils.input_choice("请选择分隔符", DELIMITER_OPTIONS)
        delimiter = None if choice == "auto" else choice
        prefix = utils.input_text("请输入前缀文本（直接回车跳过）", default="", keep_spaces=True)
        suffix = utils.input_text("请输入后缀文本（直接回车跳过）", default="", keep_spaces=True)
        qualifier = utils.input_choice("请选择文本标记模式", list(dp.QUALIFIER_MODES.items()))
        result = dp.column_to_row(df, column, delimiter, prefix, suffix, qualifier)
        self._set_df(result, "列转行", f"字段={column}")

    def _replace_enum(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择需要替换的字段")
        path = utils.input_existing_file("请输入映射文件路径（第一列原值，第二列新值）",
                                         extensions=(".csv", ".xlsx", ".xls"))
        mapping = data_io.load_mapping_file(path)
        result = dp.replace_enum_values(df, column, mapping)
        self._set_df(result, "枚举值替换", f"字段={column}, 映射条目={len(mapping)}")

    def _format_numeric(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择数值字段", numeric=True)
        places = utils.input_int("请输入小数位数", default=2, min_value=0, max_value=15)
        number_format = utils.input_choice("请选择数值格式", NUMBER_FORMAT_OPTIONS)
        result = dp.format_numeric(df, column, places, number_format)
        self._set_df(result, "数值格式化", f"字段={column}, 小数位={places}, 格式={number_format}")

    def _standardize_date(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择日期字段")
        choice = utils.input_choice("请选择日期格式", DATE_OPTIONS)
        if choice == "iso":
            fmt = dp.DATE_ISO_FORMAT
        else:
            fmt = utils.input_text("请输入日期格式（如 %Y/%m/%d）")
            dp.validate_date_format(fmt)
        result = dp.standardize_dates(df, column, fmt)
        self._set_df(result, "日期标准化", f"字段={column}, 格式={fmt}")

    def _process_string(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择文本字段")
        mode = utils.input_choice("请选择字符串处理模式", list(dp.STRING_MODES.items()))
        result = dp.process_strings(df, column, mode)
        self._set_df(result, "字符串处理", f"字段={column}, 模式={mode}")

    # ------------------------------------------------------------------ group 3
    def _group_clean(self):
        return self._submenu("数据内容清洗", [
            ("1", "缺失值统计", self._missing_stats),
            ("2", "缺失值处理（删除/填充）", self._handle_missing),
            ("3", "IQR异常值检测", self._detect_iqr),
            ("4", "异常值处理（标记/截断/删除）", self._handle_outliers),
            ("5", "Z-score标准化", self._zscore_column),
        ])

    def _missing_stats(self):
        df = self._require_data()
        stats = dp.missing_statistics(df)
        print("\n按字段统计：")
        print(stats["by_field"].to_string(index=False))
        print("\n按记录统计：")
        print(stats["by_record"].to_string(index=False))
        print(f"\n总缺失单元格：{stats['total_missing']}，总缺失比例：{stats['total_proportion']:.2%}")
        print(f"完整记录数：{stats['complete_records']} / {stats['record_count']}")
        self.history.add("缺失值统计", f"总缺失比例={stats['total_proportion']:.2%}", stats["by_field"])

    def _handle_missing(self):
        df = self._require_data()
        mode = utils.input_choice("请选择处理方式", [("delete", "删除缺失记录"), ("fill", "填充缺失值")])
        if mode == "delete":
            scope = utils.input_choice("请选择删除范围", [("all", "所有字段"), ("column", "指定字段")])
            columns = None if scope == "all" else [utils.pick_column(df, "请选择字段")]
            before = len(df)
            result = dp.delete_missing_rows(df, columns)
            self._set_df(result, "删除缺失值", f"删除记录数={before - len(result)}")
        else:
            column = utils.pick_column(df, "请选择需要填充的字段")
            method = utils.input_choice("请选择填充方式", [
                ("mean", "均值（数值型）"), ("median", "中位数（数值型）"), ("mode", "众数"),
                ("ffill", "前向填充"), ("bfill", "后向填充"), ("zero", "填充0（数值型）"),
                ("constant", "指定常量"),
            ])
            if method == "constant":
                value = utils.input_text("请输入填充常量", allow_empty=True)
                method = f"constant:{value}"
            result = dp.handle_missing_values_fill(df, column, method)
            self._set_df(result, "缺失值填充", f"字段={column}, 方式={method}")

    def _detect_iqr(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择数值字段", numeric=True)
        lower, upper = analysis.outlier_bounds(df, column, "iqr")
        outliers = analysis.detect_outliers_iqr(df, column)
        print(f"IQR下界：{lower:.4f}，上界：{upper:.4f}")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / max(len(df), 1):.2%}）")
        if not outliers.empty:
            print(outliers.head(20).to_string())
        self.history.add("IQR异常值检测", f"字段={column}, 异常值数量={len(outliers)}",
                         outliers if not outliers.empty else None)

    def _handle_outliers(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择数值字段", numeric=True)
        method = utils.input_choice("请选择检测算法", [("iqr", "IQR算法"), ("zscore", "Z-score算法")])
        threshold = 3.0
        if method == "zscore":
            threshold = utils.input_float("请输入Z-score阈值", default=3.0, min_value=0.1)
        handling = utils.input_choice("请选择处理方式", [
            ("mark", "标记异常值（新增标记列）"),
            ("clip", "替换为边界值（截断）"),
            ("remove", "删除异常记录"),
        ])
        result = dp.handle_outliers(df, column, handling, method, threshold)
        self._set_df(result, "异常值处理", f"字段={column}, 算法={method}, 方式={handling}")

    def _zscore_column(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择数值字段", numeric=True)
        new_col = f"{column}_zscore"
        result = df.copy()
        result[new_col] = analysis.zscore_normalize(df[column]).values
        self._set_df(result, "Z-score标准化", f"字段={column}, 新增列={new_col}")

    # ------------------------------------------------------------------ group 4
    def _group_stats(self):
        return self._submenu("统计分析", [
            ("1", "描述性统计", self._descriptive),
            ("2", "频数分布（等宽/等频分箱）", self._frequency_distribution),
            ("3", "相关系数（Pearson/Spearman）", self._correlation),
        ])

    def _descriptive(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择字段")
        stats = analysis.get_descriptive_stats(df, column)
        if "counts" in stats:
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [stats["frequencies"][k] for k in stats["counts"]],
            })
            print(table.to_string(index=False))
            print(f"众数：{', '.join(stats['mode'])}")
            print(f"唯一值数量：{stats['unique_count']}")
            self.history.add("描述性统计", f"分类字段={column}", table)
        else:
            q = stats["quartiles"]
            table = pd.DataFrame([
                ("均值", stats["mean"]), ("中位数", stats["median"]),
                ("标准差（样本）", stats["std"]), ("极差", stats["range"]),
                ("25%分位数", q["25%"]), ("75%分位数", q["75%"]),
            ], columns=["指标", "数值"])
            print(table.to_string(index=False))
            self.history.add("描述性统计", f"数值字段={column}", table)

    def _frequency_distribution(self):
        df = self._require_data()
        column = utils.pick_column(df, "请选择数值字段", numeric=True)
        method = utils.input_choice("请选择分箱方式", [("width", "等宽分箱"), ("frequency", "等频分箱")])
        bins = utils.input_int("请输入分箱数量", default=10, min_value=2, max_value=100)
        table = analysis.frequency_distribution(df, column, method, bins)
        print(table.to_string(index=False))
        self.history.add("频数分布", f"字段={column}, 方式={method}, 分箱数={bins}", table)

    def _correlation(self):
        df = self._require_data()
        col1 = utils.pick_column(df, "请选择第一个数值字段", numeric=True)
        while True:
            col2 = utils.pick_column(df, "请选择第二个数值字段", numeric=True)
            if col2 != col1:
                break
            print("两个字段不能相同，请重新选择。")
        method = utils.input_choice("请选择相关系数方法", [("pearson", "Pearson"), ("spearman", "Spearman")])
        coef = analysis.correlation(df, col1, col2, method)
        print(f"{method} 相关系数：{coef:.4f}")
        table = pd.DataFrame([{"字段1": col1, "字段2": col2, "方法": method, "相关系数": coef}])
        self.history.add("相关系数", f"{col1} vs {col2}, 系数={coef:.4f}", table)

    # ------------------------------------------------------------------ group 5
    def _group_export(self):
        return self._submenu("数据拆分与导出", [
            ("1", "按字段拆分并导出Excel（每个取值一个文件，工作表名为取值）", self._export_excel),
            ("2", "按字段拆分并批量导出CSV", self._export_csv),
        ])

    def _ask_formatting_rule(self):
        if not utils.input_yes_no("是否应用格式化规则？", default=False):
            return None
        decimal_places = utils.input_optional_int("请输入数值小数位数", 0, 15)
        number_format = utils.input_choice("请选择数值格式", [("none", "不设置")] + NUMBER_FORMAT_OPTIONS)
        date_format = utils.input_text("请输入日期输出格式（如 %Y-%m-%d，直接回车跳过）", default="")
        if date_format:
            dp.validate_date_format(date_format)
        string_mode = utils.input_choice("请选择字符串处理模式",
                                         [("none", "不设置")] + list(dp.STRING_MODES.items()))
        return FormattingRule(
            decimal_places=decimal_places,
            number_format=None if number_format == "none" else number_format,
            date_format=date_format or None,
            string_processing_mode=None if string_mode == "none" else string_mode,
        )

    def _print_outputs(self, outputs):
        print(f"共生成 {len(outputs)} 个文件：")
        for o in outputs:
            sheet = o.sheet_name or "-"
            print(f"  {o.file_path}（工作表：{sheet}）")

    def _export_excel(self):
        df = self._require_data()
        field = utils.pick_column(df, "请选择拆分字段")
        rule = self._ask_formatting_rule()
        out_dir = utils.input_text("请输入输出目录", default="output")
        outputs = export.export_split_excel(df, field, out_dir, rule)
        self._print_outputs(outputs)
        self.history.add("拆分导出Excel", f"字段={field}, 文件数={len(outputs)}")

    def _export_csv(self):
        df = self._require_data()
        field = utils.pick_column(df, "请选择拆分字段")
        delim = utils.input_choice("请选择CSV分隔符", [(",", "逗号"), (";", "分号"), ("\t", "制表符")])
        rule = self._ask_formatting_rule()
        out_dir = utils.input_text("请输入输出目录", default="output")
        outputs = export.export_split_csv(df, field, out_dir, rule, delimiter=delim)
        self._print_outputs(outputs)
        self.history.add("批量导出CSV", f"字段={field}, 文件数={len(outputs)}")

    # ------------------------------------------------------------------ group 6
    def _group_history(self):
        return self._submenu("操作历史", [
            ("1", "查看历史记录列表", self._view_history),
            ("2", "显示历史结果数据", self._show_history_result),
            ("3", "加载历史结果为当前数据", self._load_history_result),
            ("4", "保存当前数据到历史", self._save_current),
        ])

    def _select_entry(self) -> int:
        entries = self.history.entries
        if not entries:
            raise ValueError("暂无历史记录。")
        return utils.input_int("请输入历史记录编号", min_value=1, max_value=len(entries)) - 1

    def _view_history(self):
        entries = self.history.entries
        if not entries:
            print("暂无历史记录。")
            return
        table = pd.DataFrame([{
            "编号": i,
            "操作类型": e.operation_type,
            "时间": e.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "摘要": e.summary,
            "结果文件": "有" if e.saved_result_path else "无",
        } for i, e in enumerate(entries, 1)])
        print(table.to_string(index=False))

    def _show_history_result(self):
        idx = self._select_entry()
        result = self.history.load_result(idx)
        print(result.head(50).to_string(index=False))

    def _load_history_result(self):
        idx = self._select_entry()
        result = self.history.load_result(idx)
        self.df = result
        print(f"已加载历史结果为当前数据：{len(result)} 行 × {result.shape[1]} 列。")

    def _save_current(self):
        df = self._require_data()
        self.history.add("手动保存", f"工作表={self.sheet_name}", df)
        print("当前数据已保存到历史记录。")
