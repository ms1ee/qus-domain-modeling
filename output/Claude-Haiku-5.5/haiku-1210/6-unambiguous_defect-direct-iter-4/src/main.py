"""Entry point: interactive command-line menu for data preprocessing and analysis."""
import os

import pandas as pd

import analysis
import data_io
import data_processor as dp
import exporter
from cli_utils import (
    GLOBAL_HELP,
    MODULE_COUNT,
    BackToMain,
    ExitApp,
    JumpTo,
    prompt,
    prompt_column,
    prompt_float,
    prompt_int,
    prompt_multi_select,
    prompt_select,
    prompt_yes_no,
)
from history_manager import HistoryManager

OUTPUT_DIR = os.path.join(os.getcwd(), "output")
DEFAULT_PREVIEW_ROWS = 10

DELIMITER_CHOICES = [
    ("自动识别", None),
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("Tab 制表符", "\t"),
]
QUOTE_CHOICES = [
    ("不添加引号", "none"),
    ("全部加引号", "all"),
    ("非数值加引号", "nonnumeric"),
    ("仅必要时加引号", "minimal"),
]
FILL_CHOICES = [
    ("均值", "mean"),
    ("中位数", "median"),
    ("众数", "mode"),
    ("前向填充", "ffill"),
    ("后向填充", "bfill"),
    ("填充为0", "zero"),
]
DATE_CHOICES = [
    ("ISO 8601 日期 (YYYY-MM-DD)", "%Y-%m-%d"),
    ("ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)", "%Y-%m-%dT%H:%M:%S"),
    ("自定义格式", None),
]
STRING_CHOICES = [
    ("转大写", "upper"),
    ("转小写", "lower"),
    ("首字母大写", "title"),
    ("去除首尾空格", "strip"),
    ("去除所有空格", "remove_spaces"),
    ("过滤特殊字符", "remove_special"),
]
NUMBER_CHOICES = [
    ("保留小数位数", "decimal"),
    ("百分比", "percent"),
    ("科学计数法", "scientific"),
]
SEP_CHOICES = [("逗号 ,", ","), ("分号 ;", ";"), ("Tab 制表符", "\t")]


def _choose(title, choices):
    idx = prompt_select(title, [label for label, _ in choices])
    return choices[idx][1]


class App:
    def __init__(self):
        self.datasets = {}
        self.active = None
        self.rules = []
        self.history = HistoryManager(OUTPUT_DIR)
        self.modules = {
            1: ("数据导入", self.menu_import),
            2: ("数据格式操作", self.menu_format),
            3: ("数据内容清洗", self.menu_clean),
            4: ("统计分析", self.menu_analysis),
            5: ("数据拆分与导出", self.menu_export),
            6: ("历史记录", self.menu_history),
        }

    # ------------------------------------------------------------ state helpers

    @property
    def df(self):
        return self.datasets.get(self.active) if self.active is not None else None

    def _require_df(self):
        if self.df is None:
            print("提示：当前没有可用数据，请先在【数据导入】中导入数据。")
            return None
        return self.df

    def _add_dataset(self, name, df, activate=True):
        unique = name
        i = 1
        while unique in self.datasets:
            unique = f"{name}_{i}"
            i += 1
        self.datasets[unique] = df
        if activate:
            self.active = unique
        print(f"已生成数据集: {unique} (行 {len(df)}, 列 {df.shape[1]})")
        return unique

    def _finish(self, operation, new_df, suffix, detail):
        key = self._add_dataset(f"{self.active}_{suffix}", new_df)
        self._print_df(new_df, 5)
        self.history.add(operation, detail)
        return key

    @staticmethod
    def _print_df(df, rows=DEFAULT_PREVIEW_ROWS):
        print(df.head(rows).to_string())
        if len(df) > rows:
            print(f"... 共 {len(df)} 行")

    @staticmethod
    def _pick_column(df, text, numeric=False):
        cols = list(df.columns)
        if numeric:
            cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
            if not cols:
                raise ValueError("当前数据中没有数值字段。")
        return prompt_column(text, cols)

    # ------------------------------------------------------------ main loop

    def _main_menu(self):
        print("\n==================== 主菜单 ====================")
        if self.df is not None:
            print(f"当前数据集: {self.active} ({len(self.df)} 行 x {self.df.shape[1]} 列)")
        else:
            print("当前数据集: 无")
        for k, (name, _) in self.modules.items():
            print(f"{k}. {name}")
        print("0. 退出程序")
        print(GLOBAL_HELP)
        return prompt_int("请选择功能", min_value=0, max_value=MODULE_COUNT)

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        target = None
        while True:
            try:
                if target is None:
                    choice = self._main_menu()
                    if choice == 0:
                        break
                    target = choice
                self.modules[target][1]()
                target = None
            except JumpTo as jump:
                target = jump.target
            except BackToMain:
                target = None
            except ExitApp:
                break
        print("程序已退出。")

    def _module_loop(self, title, options):
        while True:
            print(f"\n-------------------- {title} --------------------")
            for i, (label, _) in enumerate(options, 1):
                print(f"{i}. {label}")
            print("0. 返回主菜单")
            choice = prompt_int("请选择操作", min_value=0, max_value=len(options))
            if choice == 0:
                return
            try:
                options[choice - 1][1]()
            except (BackToMain, JumpTo, ExitApp):
                raise
            except Exception as exc:  # user-facing error reporting
                print(f"操作失败：{exc}")

    # ------------------------------------------------------------ 1. data import

    def menu_import(self):
        self._module_loop("数据导入", [
            ("导入Excel文件（自动识别工作表）", self._import_excel),
            ("切换当前数据集/工作表", self._switch_dataset),
            ("查看数据元数据", self._show_metadata),
            ("数据预览", self._preview),
        ])

    def _import_excel(self):
        path = prompt("请输入Excel文件路径(.xlsx/.xls)").strip().strip('"')
        data_io.validate_excel_path(path)
        sheets = data_io.list_sheets(path)
        print(f"共检测到 {len(sheets)} 个工作表:")
        if len(sheets) == 1:
            idx = [0]
        else:
            idx = prompt_multi_select("请选择要导入的工作表", sheets)
        names = [sheets[i] for i in idx]
        loaded = data_io.read_sheets(path, names)
        base = os.path.basename(path)
        first = None
        for name in names:
            key = self._add_dataset(f"{base}[{name}]", loaded[name], activate=(first is None))
            if first is None:
                first = key
        self.active = first
        print(f"当前数据集已切换为: {self.active}")
        self.history.add("数据导入", f"导入 {path}，工作表: {', '.join(names)}")

    def _switch_dataset(self):
        if not self.datasets:
            print("提示：当前没有已导入的数据集。")
            return
        names = list(self.datasets.keys())
        default = names.index(self.active) if self.active in names else 0
        idx = prompt_select("请选择数据集", names, default=default)
        self.active = names[idx]
        print(f"当前数据集已切换为: {self.active}")

    def _show_metadata(self):
        df = self._require_df()
        if df is None:
            return
        meta = data_io.get_metadata(df)
        print(f"行数: {len(df)}  列数: {df.shape[1]}")
        print(meta.to_string(index=False, formatters={"缺失比例": lambda x: f"{x:.2%}"}))

    def _preview(self):
        df = self._require_df()
        if df is None:
            return
        n = prompt_int("请输入预览行数", default=DEFAULT_PREVIEW_ROWS, min_value=1, max_value=100000)
        print(data_io.preview(df, n).to_string())

    # ------------------------------------------------------------ 2. format operations

    def menu_format(self):
        self._module_loop("数据格式操作", [
            ("行转列（按键聚合）", self._row_to_column),
            ("列转行（按分隔符拆分）", self._column_to_row),
            ("枚举值映射替换", self._map_values),
            ("数值格式化", self._format_numbers),
            ("日期标准化", self._standardize_dates),
            ("字符串处理", self._string_process),
        ])

    def _row_to_column(self):
        df = self._require_df()
        if df is None:
            return
        key = self._pick_column(df, "请选择聚合键字段")
        value = self._pick_column(df, "请选择值字段")
        mode_idx = prompt_select("转换模式", ["展开为多列（每个键一行，值分列）", "合并为单列（同键值用连接符连接）"])
        mode = "expand" if mode_idx == 0 else "join"
        connector = prompt("连接符", default=",") if mode == "join" else ","
        prefix = prompt("前缀文本（可留空）", default="")
        suffix = prompt("后缀文本（可留空）", default="")
        result = dp.row_to_column(df, key, value, mode=mode, connector=connector, prefix=prefix, suffix=suffix)
        self._finish("行转列", result, "行转列",
                     f"键={key}, 值={value}, 模式={mode}, 连接符={connector!r}, 前缀={prefix!r}, 后缀={suffix!r}")

    def _column_to_row(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择需要拆分的字段")
        delim = _choose("分隔符选择", DELIMITER_CHOICES)
        if delim is None:
            print(f"识别到的分隔符: {dp.detect_delimiter(df[col])!r}")
        prefix = prompt("每项前缀文本（可留空）", default="")
        suffix = prompt("每项后缀文本（可留空）", default="")
        quote = _choose("文本标记（引号）模式", QUOTE_CHOICES)
        keep = prompt_yes_no("是否保留其他字段", default=True)
        result = dp.column_to_row(df, col, delimiter=delim, prefix=prefix, suffix=suffix,
                                  quote=quote, keep_other=keep)
        self._finish("列转行", result, "列转行",
                     f"字段={col}, 分隔符={delim!r}, 引号模式={quote}, 前缀={prefix!r}, 后缀={suffix!r}")

    def _map_values(self):
        df = self._require_df()
        if df is None:
            return
        path = prompt("请输入映射文件路径（两列：原值、新值；.xlsx/.xls/.csv）").strip().strip('"')
        col = self._pick_column(df, "请选择需要替换的字段")
        mapping = dp.load_mapping_file(path)
        print(f"已加载映射记录 {len(mapping)} 条")
        result = dp.map_values(df, col, mapping)
        self._finish("枚举值映射替换", result, "映射", f"字段={col}, 映射文件={path}")

    def _format_numbers(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择数值字段", numeric=True)
        decimals = prompt_int("小数位数", default=2, min_value=0, max_value=10)
        mode = _choose("数值格式化方式", NUMBER_CHOICES)
        result = dp.format_numbers(df, col, decimals=decimals, mode=mode)
        self._finish("数值格式化", result, "数值格式化", f"字段={col}, 小数位={decimals}, 模式={mode}")

    def _standardize_dates(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择日期字段")
        idx = prompt_select("日期格式", [label for label, _ in DATE_CHOICES])
        fmt = DATE_CHOICES[idx][1]
        if fmt is None:
            fmt = prompt("请输入自定义日期格式（如 %Y年%m月%d日）")
        result = dp.standardize_dates(df, col, fmt=fmt)
        self._finish("日期标准化", result, "日期", f"字段={col}, 格式={fmt}")

    def _string_process(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择字符串字段")
        mode = _choose("字符串处理模式", STRING_CHOICES)
        result = dp.string_process(df, col, mode)
        self._finish("字符串处理", result, "字符串", f"字段={col}, 模式={mode}")

    # ------------------------------------------------------------ 3. cleaning

    def menu_clean(self):
        self._module_loop("数据内容清洗", [
            ("缺失值统计", self._missing_stats),
            ("缺失值处理（删除/填充）", self._handle_missing),
            ("异常值检测（IQR / Z-score）", self._detect_outliers),
            ("异常值处理（标记/截断/替换）", self._handle_outliers),
            ("Z-score 标准化", self._zscore),
        ])

    def _missing_stats(self):
        df = self._require_df()
        if df is None:
            return
        field_df, record_df = dp.missing_summary(df)
        total_missing = int(df.isna().sum().sum())
        if df.size:
            print(f"总缺失单元格: {total_missing} ({total_missing / df.size:.2%})")
        print("\n按字段统计:")
        print(field_df.to_string(index=False, formatters={"缺失比例": lambda x: f"{x:.2%}"}))
        print(f"\n按记录统计: 存在缺失的记录共 {len(record_df)} 条")
        if len(record_df):
            print(record_df.head(DEFAULT_PREVIEW_ROWS).to_string(index=False))
        self.history.add("缺失值统计", f"数据集 {self.active}", field_df)

    def _handle_missing(self):
        df = self._require_df()
        if df is None:
            return
        idx = prompt_select("缺失值处理方式", [
            "删除含缺失值的记录",
            "删除全部字段均缺失的记录",
            "按方法填充指定字段",
            "用常量填充指定字段",
        ])
        if idx == 0:
            result = dp.delete_missing(df, how="any")
            detail = "删除含缺失值的记录"
        elif idx == 1:
            result = dp.delete_missing(df, how="all")
            detail = "删除全部缺失的记录"
        elif idx == 2:
            col = self._pick_column(df, "请选择需要填充的字段")
            method = _choose("填充方法", FILL_CHOICES)
            result = dp.handle_missing_values_fill(df, col, method)
            detail = f"字段={col}, 填充方法={method}"
        else:
            col = self._pick_column(df, "请选择需要填充的字段")
            value = prompt("请输入填充常量值")
            result = dp.fill_constant_value(df, col, value)
            detail = f"字段={col}, 常量={value}"
        self._finish("缺失值处理", result, "缺失处理", detail)

    def _detect_outliers(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择数值字段", numeric=True)
        idx = prompt_select("检测方法", ["IQR 四分位距法（1.5倍IQR规则）", "Z-score 标准分法"])
        if idx == 0:
            q1, q3, lower, upper = analysis.iqr_bounds(df, col)
            print(f"Q1={q1:.4f}, Q3={q3:.4f}, 下界={lower:.4f}, 上界={upper:.4f}")
            outliers = analysis.detect_outliers_iqr(df, col)
            method_name = "IQR"
        else:
            threshold = prompt_float("Z-score 阈值", default=3.0, min_value=0.1)
            outliers = analysis.detect_outliers_zscore(df, col, threshold)
            method_name = f"Z-score(阈值={threshold})"
        ratio = len(outliers) / len(df) if len(df) else 0.0
        print(f"检测到异常值 {len(outliers)} 条（占比 {ratio:.2%}）")
        if len(outliers):
            print(outliers.head(DEFAULT_PREVIEW_ROWS).to_string())
        self.history.add("异常值检测", f"字段={col}, 方法={method_name}", outliers)

    def _handle_outliers(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择数值字段", numeric=True)
        method_idx = prompt_select("检测方法", ["IQR 四分位距法", "Z-score 标准分法"])
        method = "iqr" if method_idx == 0 else "zscore"
        threshold = 3.0
        if method == "zscore":
            threshold = prompt_float("Z-score 阈值", default=3.0, min_value=0.1)
        action = _choose("异常值处理方式", [
            ("标记异常值（新增标记列）", "mark"),
            ("截断为边界值（缩尾）", "cap"),
            ("替换为缺失值", "nan"),
        ])
        count = int(analysis.outlier_mask(df, col, method, threshold).sum())
        result = dp.handle_outliers(df, col, action=action, method=method, threshold=threshold)
        print(f"已处理异常值 {count} 个")
        self._finish("异常值处理", result, "异常处理",
                     f"字段={col}, 方法={method}, 阈值={threshold}, 处理={action}")

    def _zscore(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择数值字段", numeric=True)
        result = dp.zscore_column(df, col)
        self._finish("Z-score标准化", result, "Z分数", f"字段={col}")

    # ------------------------------------------------------------ 4. analysis

    def menu_analysis(self):
        self._module_loop("统计分析", [
            ("描述性统计", self._descriptive),
            ("频数分布（等宽/等频分箱）", self._frequency),
            ("相关系数矩阵（Pearson/Spearman）", self._correlation),
        ])

    @staticmethod
    def _stats_frame(stats):
        if "mean" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差（样本）", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数(Q1)", stats["quartiles"]["25%"]),
                ("75%分位数(Q3)", stats["quartiles"]["75%"]),
            ]
            return pd.DataFrame(rows, columns=["指标", "值"])
        counts = stats["counts"]
        freqs = stats["frequencies"]
        return pd.DataFrame({
            "取值": [str(k) for k in counts],
            "频数": list(counts.values()),
            "频率": [freqs[k] for k in counts],
        })

    def _descriptive(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择字段")
        stats = analysis.get_descriptive_stats(df, col)
        frame = self._stats_frame(stats)
        print(f"\n字段 {col} 的描述性统计:")
        if "mean" in stats:
            for name, value in [("均值", stats["mean"]), ("中位数", stats["median"]),
                                ("标准差（样本）", stats["std"]), ("极差", stats["range"]),
                                ("25%分位数(Q1)", stats["quartiles"]["25%"]),
                                ("75%分位数(Q3)", stats["quartiles"]["75%"])]:
                print(f"  {name}: {value:.6g}")
        else:
            print(f"  唯一值数量: {stats['unique_count']}")
            print(f"  众数: {', '.join(str(m) for m in stats['mode']) if stats['mode'] else '无'}")
            print(frame.head(20).to_string(index=False))
        self.history.add("描述性统计", f"字段={col}", frame)

    def _frequency(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择数值字段", numeric=True)
        bins = prompt_int("分箱数", default=10, min_value=1, max_value=200)
        idx = prompt_select("分箱方法", ["等宽分箱", "等频分箱"])
        method = "width" if idx == 0 else "frequency"
        table = analysis.frequency_distribution(df, col, bins=bins, method=method)
        print(table.to_string(index=False))
        self.history.add("频数分布", f"字段={col}, 分箱数={bins}, 方法={method}", table)

    def _correlation(self):
        df = self._require_df()
        if df is None:
            return
        idx = prompt_select("相关系数方法", ["Pearson", "Spearman"])
        method = "pearson" if idx == 0 else "spearman"
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        if len(numeric_cols) < 2:
            raise ValueError("至少需要两个数值字段才能计算相关系数。")
        print("数值字段: " + ", ".join(str(c) for c in numeric_cols))
        text = prompt("请输入参与计算的字段名（逗号分隔，直接回车使用全部数值字段）", default="")
        if text.strip():
            cols = [s.strip() for s in text.replace("，", ",").split(",") if s.strip()]
            for c in cols:
                if c not in [str(x) for x in df.columns]:
                    raise ValueError(f"字段不存在: {c}")
            lookup = {str(x): x for x in df.columns}
            cols = [lookup[c] for c in cols]
        else:
            cols = numeric_cols
        corr = analysis.correlation_matrix(df, method=method, columns=cols)
        print(corr.round(4).to_string())
        frame = corr.reset_index().rename(columns={"index": "字段"})
        self.history.add("相关系数矩阵", f"方法={method}, 字段={', '.join(str(c) for c in cols)}", frame)

    # ------------------------------------------------------------ 5. split & export

    def menu_export(self):
        self._module_loop("数据拆分与导出", [
            ("配置导出格式规则", self._configure_rules),
            ("按字段拆分并导出Excel", self._export_excel),
            ("批量导出CSV", self._export_csv),
        ])

    @staticmethod
    def _describe_rule(rule):
        t = rule.get("type")
        if t == "map":
            return f"映射 [{rule['column']}] <- {rule['mapping_file']}"
        if t == "number":
            return f"数值 [{rule['column']}] 小数{rule['decimals']}位, 模式={rule['mode']}"
        if t == "date":
            return f"日期 [{rule['column']}] 格式={rule['fmt']}"
        return f"字符串 [{rule['column']}] 模式={rule['mode']}"

    def _configure_rules(self):
        df = self._require_df()
        if df is None:
            return
        while True:
            print("\n当前导出格式规则:")
            if not self.rules:
                print("  (无)")
            for i, rule in enumerate(self.rules, 1):
                print(f"  {i}. {self._describe_rule(rule)}")
            choice = prompt_int(
                "请选择: 1 添加映射规则 2 添加数值格式化 3 添加日期规则 4 添加字符串规则 5 清空规则 0 返回",
                default=0, min_value=0, max_value=5)
            if choice == 0:
                return
            if choice == 5:
                self.rules.clear()
                print("已清空全部规则。")
                continue
            col = self._pick_column(df, "请选择字段")
            if choice == 1:
                path = prompt("请输入映射文件路径").strip().strip('"')
                if not os.path.isfile(path):
                    print("输入错误：映射文件不存在。")
                    continue
                rule = {"type": "map", "column": col, "mapping_file": path}
            elif choice == 2:
                decimals = prompt_int("小数位数", default=2, min_value=0, max_value=10)
                mode = _choose("数值格式化方式", NUMBER_CHOICES)
                rule = {"type": "number", "column": col, "decimals": decimals, "mode": mode}
            elif choice == 3:
                fmt = _choose("日期格式", DATE_CHOICES)
                if fmt is None:
                    fmt = prompt("请输入自定义日期格式")
                rule = {"type": "date", "column": col, "fmt": fmt}
            else:
                mode = _choose("字符串处理模式", STRING_CHOICES)
                rule = {"type": "string", "column": col, "mode": mode}
            self.rules.append(rule)
            print("规则已添加。")

    def _export_excel(self):
        df = self._require_df()
        if df is None:
            return
        col = self._pick_column(df, "请选择拆分字段")
        idx = prompt_select("导出方式", [
            "每个分组单独保存为一个Excel文件",
            "所有分组保存在一个工作簿，工作表名为分组值",
        ])
        apply_rules = prompt_yes_no("是否应用已配置的格式规则", default=bool(self.rules))
        base = os.path.join(OUTPUT_DIR, "export_excel")
        out_dir = prompt("请输入输出目录", default=base)
        work = dp.apply_format_rules(df, self.rules) if apply_rules else df
        groups = exporter.split_by_column(work, col)
        print(f"共拆分为 {len(groups)} 个分组: {', '.join(list(groups.keys())[:20])}")
        if idx == 0:
            paths = exporter.export_split_separate(groups, out_dir)
        else:
            path = os.path.join(out_dir, f"{exporter.sanitize_filename(self.active)}_拆分.xlsx")
            paths = [exporter.export_split_workbook(groups, path)]
        for p in paths:
            print(f"已导出: {p}")
        self.history.add("拆分导出Excel", f"字段={col}, 分组数={len(groups)}, 规则={apply_rules}")

    def _export_csv(self):
        df = self._require_df()
        if df is None:
            return
        split = prompt_yes_no("是否按字段拆分导出（否则导出整表为单个文件）", default=True)
        work = dp.apply_format_rules(df, self.rules) if (self.rules and prompt_yes_no(
            "是否应用已配置的格式规则", default=True)) else df
        if split:
            col = self._pick_column(work, "请选择拆分字段")
            groups = exporter.split_by_column(work, col)
        else:
            groups = {exporter.sanitize_filename(self.active): work}
        sep = _choose("CSV 分隔符", SEP_CHOICES)
        encoding = prompt("编码格式", default="utf-8-sig")
        out_dir = prompt("请输入输出目录", default=os.path.join(OUTPUT_DIR, "export_csv"))
        paths = exporter.export_csv_batch(groups, out_dir, encoding=encoding, sep=sep)
        for p in paths:
            print(f"已导出: {p}")
        self.history.add("批量导出CSV", f"分组数={len(groups)}, 编码={encoding}")

    # ------------------------------------------------------------ 6. history

    def menu_history(self):
        self._module_loop("历史记录", [
            ("查看历史记录列表", self._history_list),
            ("查看某条历史结果", self._history_view),
            ("加载历史结果为当前数据集", self._history_load),
            ("保存当前数据集到文件", self._save_current),
        ])

    def _history_list(self):
        recs = self.history.records
        if not recs:
            print("暂无历史记录。")
            return
        for r in recs:
            print(f"[{r.get('id')}] {r.get('time')}  {r.get('operation')}  {r.get('detail', '')}"
                  f"  结果文件: {r.get('result_file') or '无'}")

    def _history_view(self):
        rid = prompt_int("请输入历史记录编号", min_value=1)
        result = self.history.load_result(rid)
        n = prompt_int("显示行数", default=DEFAULT_PREVIEW_ROWS, min_value=1, max_value=100000)
        print(result.head(n).to_string())

    def _history_load(self):
        rid = prompt_int("请输入历史记录编号", min_value=1)
        result = self.history.load_result(rid)
        self._add_dataset(f"历史结果_{rid}", result)
        self.history.add("加载历史结果", f"记录编号={rid}")

    def _save_current(self):
        df = self._require_df()
        if df is None:
            return
        default_path = os.path.join(OUTPUT_DIR, f"{exporter.sanitize_filename(self.active)}.xlsx")
        path = prompt("请输入保存路径（.xlsx 或 .csv）", default=default_path).strip().strip('"')
        if path.lower().endswith(".csv"):
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            df.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            if not path.lower().endswith(".xlsx"):
                path += ".xlsx"
            exporter.export_excel(df, path)
        print(f"已保存到: {path}")
        self.history.add("保存数据集", f"数据集={self.active}, 路径={path}")


if __name__ == "__main__":
    App().run()
