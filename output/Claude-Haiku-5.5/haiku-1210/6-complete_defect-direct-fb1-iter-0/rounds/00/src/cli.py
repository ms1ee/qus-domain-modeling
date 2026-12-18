"""命令行交互主控：菜单系统、状态管理与各功能调度。"""

import os

import pandas as pd

from src import analysis as an
from src import data_processor as dp
from src import formatting as fm
from src import splitting as sp
from src import transform as tf
from src.data_io import (
    DataImportError,
    NUMERIC,
    CATEGORICAL,
    DATE,
    dataset_overview,
    get_metadata,
    infer_column_type,
    list_sheet_names,
    preview,
    read_sheets,
)
from src.history import HistoryManager
from src.ui import (
    ExitProgram,
    SwitchModule,
    ask,
    ask_int,
    ask_option,
    ask_text,
    ask_yes_no,
    choose,
    parse_index_list,
    print_menu,
)

FILL_METHOD_OPTIONS = [
    ("均值填充（数值）", "mean"),
    ("中位数填充（数值）", "median"),
    ("众数填充", "mode"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
    ("填充为0/空字符串", "zero"),
]

OUTLIER_REPLACE_OPTIONS = [
    ("替换为中位数", "median"),
    ("截断至IQR边界", "bound"),
    ("置为缺失值", "nan"),
]


def _fmt(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "无"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


class DataToolApp:
    """数据预处理与分析工具的命令行应用。"""

    def __init__(self):
        self.datasets = {}
        self.active_name = None
        self.preview_rows = 5
        self.format_config = {"decimals": None, "date_format": None, "string_mode": None}
        self.history = HistoryManager()

    # ------------------------------------------------------------------ 主循环
    def run(self):
        print("欢迎使用数据预处理与分析工具")
        print("提示：任意输入处可输入 /1~/6 直接切换功能，/m 返回主菜单，/q 退出程序。")
        target = None
        while True:
            try:
                if target is None:
                    choice = self._main_menu()
                    if choice == 0:
                        print("已退出程序，再见！")
                        return
                    target = choice
                self._dispatch(target)
                target = None
            except SwitchModule as exc:
                target = exc.target
            except ExitProgram:
                print("已退出程序，再见！")
                return
            except (KeyboardInterrupt, EOFError):
                print("\n程序已中断，再见！")
                return

    def _main_menu(self):
        print_menu(
            "主菜单",
            ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "历史记录"],
            zero_label="退出程序",
        )
        return ask_option("请选择功能", 6)

    def _dispatch(self, target):
        handlers = {
            1: self._menu_import,
            2: self._menu_format,
            3: self._menu_clean,
            4: self._menu_analysis,
            5: self._menu_export,
            6: self._menu_history,
        }
        handlers[target]()

    # ------------------------------------------------------------------ 公共辅助
    def _active_df(self):
        if self.active_name is None or self.active_name not in self.datasets:
            print("错误：当前没有可用数据，请先在『数据导入』中导入数据。")
            return None
        return self.datasets[self.active_name]

    def _unique_name(self, base):
        if base not in self.datasets:
            return base
        index = 2
        while f"{base}_{index}" in self.datasets:
            index += 1
        return f"{base}_{index}"

    def _select_column(self, df, kind=None, prompt="请选择字段"):
        columns = []
        for col in df.columns:
            col_type = infer_column_type(df[col])
            if kind is None or col_type == kind:
                columns.append((col, col_type))
        if not columns:
            label = kind or ""
            print(f"错误：当前数据中没有可用的{label}字段。")
            return None
        print("\n可选字段：")
        for i, (col, col_type) in enumerate(columns, 1):
            print(f"  {i}. {col}（{col_type}）")
        idx = ask_int(prompt, 1, len(columns))
        return columns[idx - 1][0]

    def _commit(self, df, operation, summary):
        print("\n结果预览：")
        print(preview(df, self.preview_rows).to_string(index=False))
        replace = ask_yes_no("是否用结果替换当前数据集？（y=替换，n=另存为新数据集）", default=True)
        if replace:
            self.datasets[self.active_name] = df
            target_name = self.active_name
        else:
            target_name = self._unique_name(f"{self.active_name}_{operation}")
            self.datasets[target_name] = df
        self.history.add(operation, summary, df)
        print(f"已保存到数据集『{target_name}』（{df.shape[0]} 行 × {df.shape[1]} 列）。")

    def _record_result(self, operation, summary, result):
        self.history.add(operation, summary, result)
        print("结果已记录到历史记录中。")

    # ------------------------------------------------------------------ 1. 数据导入
    def _menu_import(self):
        while True:
            print_menu("数据导入", [
                "导入Excel文件（选择工作表，支持批量导入）",
                "查看当前数据元数据",
                "数据预览",
                "切换当前数据集",
                "查看已导入数据集",
            ])
            choice = ask_option("请选择", 5)
            if choice == 0:
                return
            if choice == 1:
                self._import_excel()
            elif choice == 2:
                df = self._active_df()
                if df is not None:
                    print(f"\n数据集『{self.active_name}』：{dataset_overview(df)}")
                    print(get_metadata(df).to_string(index=False))
            elif choice == 3:
                df = self._active_df()
                if df is not None:
                    self.preview_rows = ask_int("请输入预览行数", 1, 1000, default=self.preview_rows)
                    print(preview(df, self.preview_rows).to_string())
            elif choice == 4:
                self._switch_dataset()
            elif choice == 5:
                self._list_datasets()

    def _import_excel(self):
        path = ask_text("请输入Excel文件路径（.xlsx/.xls）")
        try:
            sheets = list_sheet_names(path)
        except DataImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"共发现 {len(sheets)} 个工作表：")
        for i, name in enumerate(sheets, 1):
            print(f"  {i}. {name}")
        raw = ask_text("请输入要导入的工作表序号（如 1,3 或 1-2，输入 all 导入全部）")
        if raw.lower() == "all":
            selected = sheets
        else:
            try:
                selected = [sheets[i] for i in parse_index_list(raw, len(sheets))]
            except ValueError as exc:
                print(f"输入无效：{exc}")
                return
        try:
            loaded = read_sheets(path, selected)
        except DataImportError as exc:
            print(f"错误：{exc}")
            return
        for name, df in loaded.items():
            key = self._unique_name(name)
            self.datasets[key] = df
            if self.active_name is None:
                self.active_name = key
            print(f"已导入工作表『{name}』为数据集『{key}』：{dataset_overview(df)}")
        self.history.add("数据导入", f"导入文件 {os.path.basename(path)} 的 {len(loaded)} 个工作表")

    def _switch_dataset(self):
        if not self.datasets:
            print("错误：尚未导入任何数据。")
            return
        names = list(self.datasets.keys())
        print("\n已导入数据集：")
        for i, name in enumerate(names, 1):
            marker = " (当前)" if name == self.active_name else ""
            print(f"  {i}. {name}{marker}")
        idx = ask_int("请选择数据集序号", 1, len(names))
        self.active_name = names[idx - 1]
        print(f"已切换到数据集『{self.active_name}』。")

    def _list_datasets(self):
        if not self.datasets:
            print("尚未导入任何数据。")
            return
        for name, df in self.datasets.items():
            marker = "*" if name == self.active_name else " "
            print(f"{marker} {name}：{dataset_overview(df)}")

    # ------------------------------------------------------------------ 2. 数据格式操作
    def _menu_format(self):
        while True:
            print_menu("数据格式操作", [
                "枚举值映射替换",
                "数值格式化",
                "日期标准化",
                "字符串处理",
                "行列转换",
                "设置格式化参数",
            ])
            choice = ask_option("请选择", 6)
            if choice == 0:
                return
            if choice == 1:
                self._op_mapping()
            elif choice == 2:
                self._op_numeric()
            elif choice == 3:
                self._op_date()
            elif choice == 4:
                self._op_string()
            elif choice == 5:
                self._menu_transform()
            elif choice == 6:
                self._op_settings()

    def _op_mapping(self):
        df = self._active_df()
        if df is None:
            return
        path = ask_text("请输入映射文件路径（第一列为原值，第二列为替换值，支持 .xlsx/.csv）")
        try:
            mapping = fm.load_mapping_file(path)
        except Exception as exc:  # noqa: BLE001
            print(f"错误：读取映射文件失败：{exc}")
            return
        col = self._select_column(df, None, "请选择要替换的字段序号")
        if col is None:
            return
        result = fm.apply_mapping(df, col, mapping)
        self._commit(result, "枚举值映射", f"字段『{col}』按 {len(mapping)} 条映射替换")

    def _op_numeric(self):
        df = self._active_df()
        if df is None:
            return
        col = self._select_column(df, NUMERIC, "请选择数值字段序号")
        if col is None:
            return
        mode = choose("请选择格式化方式", [(label, key) for key, label in fm.NUMERIC_MODE_LABELS.items()])
        default_decimals = self.format_config["decimals"] if self.format_config["decimals"] is not None else 2
        decimals = ask_int("请输入小数位数", 0, 10, default=default_decimals)
        result = fm.format_numeric(df, col, mode=mode, decimals=decimals)
        self._commit(result, "数值格式化", f"字段『{col}』{fm.NUMERIC_MODE_LABELS[mode]}，{decimals}位小数")

    def _op_date(self):
        df = self._active_df()
        if df is None:
            return
        col = self._select_column(df, None, "请选择日期字段序号")
        if col is None:
            return
        fmt = choose("请选择目标日期格式", fm.DATE_FORMAT_OPTIONS)
        result = fm.standardize_dates(df, col, fmt)
        self._commit(result, "日期标准化", f"字段『{col}』统一为格式 {fmt}")

    def _op_string(self):
        df = self._active_df()
        if df is None:
            return
        col = self._select_column(df, None, "请选择文本字段序号")
        if col is None:
            return
        mode = choose("请选择字符串处理方式", [(label, key) for key, label in fm.STRING_MODE_LABELS.items()])
        result = fm.string_process(df, col, mode)
        self._commit(result, "字符串处理", f"字段『{col}』执行『{fm.STRING_MODE_LABELS[mode]}』")

    def _menu_transform(self):
        df = self._active_df()
        if df is None:
            return
        print_menu("行列转换", ["行转列（按关键字段聚合）", "列转行（逐行模式）"])
        choice = ask_option("请选择", 2)
        if choice == 1:
            self._op_row_to_column(df)
        elif choice == 2:
            self._op_column_to_row(df)

    def _op_row_to_column(self, df):
        key = self._select_column(df, None, "请选择关键字段（分组依据）序号")
        if key is None:
            return
        value = self._select_column(df, None, "请选择值字段序号")
        if value is None:
            return
        if key == value:
            print("错误：关键字段与值字段不能相同。")
            return
        delimiter = choose("请选择分隔符", tf.DELIMITER_OPTIONS)
        connector = ask_text("请输入中间连接符（无则直接回车）", allow_empty=True)
        prefix = ask_text("请输入前缀文本（无则直接回车）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（无则直接回车）", allow_empty=True)
        try:
            result = tf.row_to_column(df, key, value, delimiter=delimiter,
                                      connector=connector, prefix=prefix, suffix=suffix)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._commit(result, "行转列", f"以『{key}』为键聚合『{value}』")

    def _op_column_to_row(self, df):
        print("\n可选字段：")
        for i, col in enumerate(df.columns, 1):
            print(f"  {i}. {col}")
        raw = ask_text("请输入要合并的字段序号（如 1,2,4 或 1-3）")
        try:
            indexes = parse_index_list(raw, len(df.columns))
        except ValueError as exc:
            print(f"输入无效：{exc}")
            return
        columns = [df.columns[i] for i in indexes]
        delimiter = choose("请选择分隔符", tf.DELIMITER_OPTIONS)
        mark = choose("请选择文本标记方式", tf.MARK_OPTIONS)
        connector = ask_text("请输入中间连接符（无则直接回车）", allow_empty=True)
        prefix = ask_text("请输入前缀文本（无则直接回车）", allow_empty=True)
        suffix = ask_text("请输入后缀文本（无则直接回车）", allow_empty=True)
        include_names = ask_yes_no("是否在每个值前加入字段名", default=False)
        try:
            result = tf.column_to_row(df, columns, delimiter=delimiter, mark=mark,
                                      prefix=prefix, suffix=suffix, connector=connector,
                                      include_field_names=include_names)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._commit(result, "列转行", f"合并字段 {', '.join(map(str, columns))}")

    def _op_settings(self):
        cfg = self.format_config
        string_label = fm.STRING_MODE_LABELS.get(cfg["string_mode"], "未设置") if cfg["string_mode"] else "未设置"
        print(f"\n当前参数：小数位数={cfg['decimals'] if cfg['decimals'] is not None else '未设置'}，"
              f"日期格式={cfg['date_format'] or '未设置'}，字符串处理={string_label}")
        while True:
            raw = ask("请输入小数位数（0-10，回车保持不变，输入 none 清除）: ")
            if raw == "":
                break
            if raw.lower() in ("none", "无"):
                cfg["decimals"] = None
                break
            if raw.isdigit() and 0 <= int(raw) <= 10:
                cfg["decimals"] = int(raw)
                break
            print("输入无效：请输入 0 到 10 之间的整数，或 none。")
        cfg["date_format"] = choose(
            "请选择导出时的日期格式",
            [("不设置", None)] + fm.DATE_FORMAT_OPTIONS,
        )
        cfg["string_mode"] = choose(
            "请选择导出时的字符串处理方式",
            [("不设置", None)] + [(label, key) for key, label in fm.STRING_MODE_LABELS.items()],
        )
        print("格式化参数已更新，可在『数据拆分与导出』中选择应用。")

    # ------------------------------------------------------------------ 3. 数据内容清洗
    def _menu_clean(self):
        while True:
            print_menu("数据内容清洗", [
                "缺失值统计",
                "缺失值处理（删除/填充）",
                "异常值检测（IQR）",
                "异常值处理（标记/替换）",
                "Z-score标准化",
            ])
            choice = ask_option("请选择", 5)
            if choice == 0:
                return
            if choice == 1:
                self._op_missing_stats()
            elif choice == 2:
                self._op_missing_handle()
            elif choice == 3:
                self._op_outlier_detect()
            elif choice == 4:
                self._op_outlier_handle()
            elif choice == 5:
                self._op_zscore()

    def _op_missing_stats(self):
        df = self._active_df()
        if df is None:
            return
        stats = dp.missing_statistics(df)
        print("\n按字段统计：")
        print(stats["by_field"].to_string(index=False, formatters={
            "缺失比例": lambda x: f"{x:.2%}"}))
        total = stats["total_rows"]
        rate = stats["rows_with_missing"] / total if total else 0.0
        print(f"\n按记录统计：共 {total} 条记录，含缺失值的记录 {stats['rows_with_missing']} 条（{rate:.2%}）")
        if stats["rows_with_missing"]:
            print("含缺失值的记录（前20条）：")
            print(stats["record_missing"].head(20).to_string(index=False))

    def _op_missing_handle(self):
        df = self._active_df()
        if df is None:
            return
        print_menu("缺失值处理", ["删除含缺失值的记录", "填充指定字段的缺失值"])
        choice = ask_option("请选择", 2)
        if choice == 0:
            return
        if choice == 1:
            scope = choose("删除范围", [("任一字段缺失即删除", None), ("指定单个字段缺失才删除", "one")])
            columns = None
            if scope == "one":
                col = self._select_column(df, None, "请选择字段序号")
                if col is None:
                    return
                columns = [col]
            before = len(df)
            result = dp.drop_missing(df, columns=columns)
            self._commit(result, "删除缺失值", f"删除 {before - len(result)} 条含缺失值的记录")
        else:
            col = self._select_column(df, None, "请选择要填充的字段序号")
            if col is None:
                return
            method = choose("请选择填充方式", FILL_METHOD_OPTIONS)
            try:
                result = dp.handle_missing_values_fill(df, col, method)
            except ValueError as exc:
                print(f"错误：{exc}")
                return
            self._commit(result, "缺失值填充", f"字段『{col}』采用 {method} 填充")

    def _op_outlier_detect(self):
        df = self._active_df()
        if df is None:
            return
        col = self._select_column(df, NUMERIC, "请选择数值字段序号")
        if col is None:
            return
        try:
            outliers = an.detect_outliers_iqr(df, col)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        q1, q3, lower, upper = an.iqr_bounds(df[col].dropna())
        print(f"\n字段『{col}』：Q1={q1:.4f}，Q3={q3:.4f}，IQR边界=[{lower:.4f}, {upper:.4f}]")
        print(f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）" if len(df) else "无数据")
        if len(outliers):
            print("异常值记录（前20条）：")
            print(outliers.head(20).to_string())
        self.history.add("异常值检测", f"字段『{col}』检测到 {len(outliers)} 个异常值")

    def _op_outlier_handle(self):
        df = self._active_df()
        if df is None:
            return
        col = self._select_column(df, NUMERIC, "请选择数值字段序号")
        if col is None:
            return
        method = choose("请选择异常值处理方式", [("标记异常值（新增标记列）", "mark")] + OUTLIER_REPLACE_OPTIONS)
        try:
            if method == "mark":
                result = an.mark_outliers_iqr(df, col)
                summary = f"字段『{col}』新增异常标记列"
            else:
                result = an.replace_outliers(df, col, strategy=method)
                summary = f"字段『{col}』异常值处理策略 {method}"
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._commit(result, "异常值处理", summary)

    def _op_zscore(self):
        df = self._active_df()
        if df is None:
            return
        col = self._select_column(df, NUMERIC, "请选择数值字段序号")
        if col is None:
            return
        try:
            result = an.zscore_normalize(df, col)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._commit(result, "Z-score标准化", f"字段『{col}』生成标准化列『{col}_zscore』")

    # ------------------------------------------------------------------ 4. 统计分析
    def _menu_analysis(self):
        while True:
            print_menu("统计分析", ["描述性统计", "频数分布分析", "相关系数分析"])
            choice = ask_option("请选择", 3)
            if choice == 0:
                return
            df = self._active_df()
            if df is None:
                continue
            if choice == 1:
                self._op_descriptive(df)
            elif choice == 2:
                self._op_distribution(df)
            elif choice == 3:
                self._op_correlation(df)

    def _op_descriptive(self, df):
        scope = choose("统计范围", [("单个字段", "one"), ("全部字段", "all")])
        if scope == "one":
            col = self._select_column(df, None, "请选择字段序号")
            if col is None:
                return
            columns = [col]
        else:
            columns = list(df.columns)
        for col in columns:
            self._print_stats(df, col)
        self.history.add("描述性统计", f"统计字段：{', '.join(map(str, columns))}")

    def _print_stats(self, df, col):
        stats = an.get_descriptive_stats(df, col)
        col_type = infer_column_type(df[col])
        print(f"\n--- 字段『{col}』（{col_type}）---")
        if "mean" in stats:
            print(f"  均值：{_fmt(stats['mean'])}")
            print(f"  中位数：{_fmt(stats['median'])}")
            print(f"  标准差：{_fmt(stats['std'])}")
            print(f"  极差：{_fmt(stats['range'])}")
            print(f"  25%分位数：{_fmt(stats['quartiles']['25%'])}")
            print(f"  75%分位数：{_fmt(stats['quartiles']['75%'])}")
        else:
            print(f"  唯一值数量：{stats['unique_count']}")
            print(f"  众数：{_fmt(stats['mode'])}")
            print("  频数及频率（前20项）：")
            for value, count in list(stats["counts"].items())[:20]:
                print(f"    {value}: {count} （{stats['frequencies'][value]:.2%}）")

    def _op_distribution(self, df):
        col = self._select_column(df, NUMERIC, "请选择数值字段序号")
        if col is None:
            return
        method = choose("请选择分箱方式", [("等宽分箱", "width"), ("等频分箱", "frequency")])
        bins = ask_int("请输入分箱数", 2, 100, default=10)
        try:
            table = an.frequency_distribution(df[col], bins=bins, method=method)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        print(table.to_string(index=False))
        self._record_result("频数分布", f"字段『{col}』{bins}个分箱（{method}）", table)

    def _op_correlation(self, df):
        numeric_cols = [c for c in df.columns if infer_column_type(df[c]) == NUMERIC]
        if len(numeric_cols) < 2:
            print("错误：至少需要两个数值字段才能计算相关系数。")
            return
        print("\n可选数值字段：")
        for i, col in enumerate(numeric_cols, 1):
            print(f"  {i}. {col}")
        raw = ask_text("请输入要分析的字段序号（如 1,2,3 或 1-3）")
        try:
            indexes = parse_index_list(raw, len(numeric_cols))
        except ValueError as exc:
            print(f"输入无效：{exc}")
            return
        columns = [numeric_cols[i] for i in indexes]
        method = choose("请选择相关系数方法", [("Pearson", "pearson"), ("Spearman", "spearman")])
        try:
            corr = an.correlation_matrix(df, columns, method=method)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        print(corr.round(4).to_string())
        self._record_result("相关系数", f"{method} 相关分析：{', '.join(columns)}", corr.reset_index().rename(columns={"index": "字段"}))

    # ------------------------------------------------------------------ 5. 数据拆分与导出
    def _menu_export(self):
        while True:
            print_menu("数据拆分与导出", ["按分类字段拆分并导出Excel", "查看拆分预览"])
            choice = ask_option("请选择", 2)
            if choice == 0:
                return
            df = self._active_df()
            if df is None:
                continue
            col = self._select_column(df, CATEGORICAL, "请选择用于拆分的分类字段序号")
            if col is None:
                continue
            if choice == 1:
                self._op_split_export(df, col)
            elif choice == 2:
                self._op_split_preview(df, col)

    def _op_split_preview(self, df, col):
        groups = sp.split_by_column(df, col)
        print(f"\n字段『{col}』共拆分为 {len(groups)} 个分组：")
        for key, sub in groups.items():
            print(f"  {key}：{len(sub)} 行  （工作表名：{sp.sanitize_sheet_name(key)}）")

    def _op_split_export(self, df, col):
        output_dir = ask_text("请输入导出目录", default="output")
        base_name = ask_text("请输入文件名前缀", default="拆分结果")
        apply_format = ask_yes_no("是否应用已配置的格式化参数导出", default=False)
        formatter = None
        if apply_format:
            types = {c: infer_column_type(df[c]) for c in df.columns}
            config = dict(self.format_config)
            formatter = lambda sub: fm.apply_format_config(sub, config, types)  # noqa: E731
        try:
            results = sp.export_split(df, col, output_dir, base_name=base_name, formatter=formatter)
        except (ValueError, OSError) as exc:
            print(f"错误：导出失败：{exc}")
            return
        print("\n导出完成：")
        for item in results:
            print(f"  文件：{item['file']}  工作表：{item['sheet']}  行数：{item['rows']}")
        self.history.add("数据拆分导出", f"按『{col}』拆分为 {len(results)} 个文件，目录：{output_dir}")

    # ------------------------------------------------------------------ 6. 历史记录
    def _menu_history(self):
        while True:
            print_menu("历史记录", [
                "查看历史记录",
                "查看某条历史结果",
                "导出某条历史结果为Excel",
                "保存历史记录索引",
                "加载历史记录索引",
            ])
            choice = ask_option("请选择", 5)
            if choice == 0:
                return
            if choice == 1:
                self._show_history()
            elif choice == 2:
                self._show_history_result()
            elif choice == 3:
                self._export_history_result()
            elif choice == 4:
                self._save_history_index()
            elif choice == 5:
                self._load_history_index()

    def _show_history(self):
        records = self.history.list_records()
        if not records:
            print("暂无历史记录。")
            return
        for i, rec in enumerate(records, 1):
            has_result = "有结果" if rec.get("result_file") else "无结果"
            print(f"{i}. [{rec['time']}] {rec['operation']} - {rec['summary']}（{has_result}）")

    def _pick_history(self):
        records = self.history.list_records()
        if not records:
            print("暂无历史记录。")
            return None
        self._show_history()
        return ask_int("请输入历史记录序号", 1, len(records)) - 1

    def _show_history_result(self):
        index = self._pick_history()
        if index is None:
            return
        try:
            result = self.history.load_result(index)
        except (ValueError, IndexError, OSError) as exc:
            print(f"错误：{exc}")
            return
        print(preview(result, self.preview_rows).to_string(index=False))

    def _export_history_result(self):
        index = self._pick_history()
        if index is None:
            return
        path = ask_text("请输入导出文件路径（.xlsx）")
        try:
            saved = self.history.export_result(index, path)
        except (ValueError, IndexError, OSError) as exc:
            print(f"错误：{exc}")
            return
        print(f"已导出到：{saved}")

    def _save_history_index(self):
        path = ask_text("请输入保存路径", default=self.history.index_file)
        try:
            saved = self.history.save_index(path)
        except OSError as exc:
            print(f"错误：保存失败：{exc}")
            return
        print(f"历史记录索引已保存到：{saved}")

    def _load_history_index(self):
        path = ask_text("请输入历史记录索引文件路径（.json）", default=self.history.index_file)
        try:
            count = self.history.load_index(path)
        except (OSError, ValueError) as exc:
            print(f"错误：加载失败：{exc}")
            return
        print(f"已加载 {count} 条历史记录。")
