"""命令行交互界面：菜单系统、输入校验与各功能流程调度。"""
import os
import re

import pandas as pd

import analysis
import data_importer
import data_processor as dp
import exporter
from history import HistoryManager
from utils import (ReturnToMain, ask, ask_choice, ask_float, ask_int,
                   ask_yes_no, print_df)

ROW_AGG = {"取首个值 (first)": "first", "拼接 (join)": "join",
           "求和 (sum)": "sum", "平均值 (mean)": "mean", "计数 (count)": "count"}
DELIMS = {"自动识别": None, "逗号 ,": ",", "分号 ;": ";", "空格": " ", "Tab 制表符": "\t"}
FIXED_DELIMS = {"逗号 ,": ",", "分号 ;": ";", "空格": " ", "Tab 制表符": "\t"}
QUOTES = {"不加引号": "none", "需要时加双引号": "auto",
          "始终加双引号": "double", "始终加单引号": "single"}
NUM_MODES = {"固定小数位": "fixed", "百分比": "percent", "科学计数法": "scientific"}
DATE_OPTS = {"ISO 8601 日期 (YYYY-MM-DD)": "%Y-%m-%d",
             "ISO 8601 日期时间 (YYYY-MM-DDTHH:MM:SS)": "%Y-%m-%dT%H:%M:%S",
             "自定义格式": "custom"}
STR_OPTS = {"转大写": "upper", "转小写": "lower", "首字母大写": "title",
            "去除所有空格": "remove_spaces", "去除首尾空格": "trim",
            "过滤特殊字符": "filter_special"}
FILL_OPTS = {"均值 (mean)": "mean", "中位数 (median)": "median", "众数 (mode)": "mode",
             "填0 (zero)": "zero", "前向填充 (ffill)": "ffill",
             "后向填充 (bfill)": "bfill", "删除缺失行 (drop)": "drop"}
DIST_OPTS = {"等宽分箱": "width", "等频分箱": "frequency"}
CORR_OPTS = {"Pearson": "pearson", "Spearman": "spearman"}
OUTLIER_METHODS = {"IQR 四分位距法": "iqr", "Z-score 法": "zscore"}
OUTLIER_STRATEGIES = {"仅标记": "mark", "截断替换为边界值": "clip", "替换为空值": "nan"}
ENCODINGS = {"UTF-8 (带BOM，Excel 兼容)": "utf-8-sig", "GBK": "gbk", "UTF-8": "utf-8"}
CSV_SEPS = {"逗号 ,": ",", "分号 ;": ";", "Tab 制表符": "\t"}
DROP_HOW = {"任一字段缺失即删除行 (any)": "any", "所有字段都缺失才删除 (all)": "all"}


def _choose(prompt, mapping):
    """从字典的标签中让用户选择，返回对应的值。"""
    labels = list(mapping.keys())
    return mapping[labels[ask_choice(prompt, labels)]]


def stats_to_frame(stats):
    """将统计结果字典转为两列表格，便于展示与保存。"""
    rows = []
    for key, value in stats.items():
        if isinstance(value, dict):
            for sub_key, sub_val in value.items():
                rows.append((f"{key}[{sub_key}]", sub_val))
        elif isinstance(value, list):
            rows.append((key, ", ".join(str(v) for v in value)))
        else:
            rows.append((key, value))
    return pd.DataFrame(rows, columns=["指标", "值"])


class App:
    """应用状态：已选文件、工作表、当前工作数据与操作历史。"""

    def __init__(self):
        self.file_path = None
        self.sheet_names = []
        self.sheets = {}
        self.df = None
        self.current_sheet = None
        self.history = HistoryManager()

    # ------------------------------------------------ 基础工具
    def require_df(self):
        if self.df is None:
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入数据。")
        return self.df

    def require_file(self):
        if not self.file_path:
            raise ValueError("请先选择 Excel 文件。")

    def _base_name(self):
        if self.file_path:
            return os.path.splitext(os.path.basename(self.file_path))[0]
        return "数据"

    def _candidates(self, kind=None):
        df = self.require_df()
        types = {c: data_importer.infer_column_type(df[c]) for c in df.columns}
        cands = [c for c in df.columns if kind is None or types[c] == kind]
        if not cands:
            raise ValueError(f"当前数据中没有{kind}字段。")
        return cands, types

    def ask_columns(self, prompt, kind=None, max_count=None, min_count=1):
        """交互选择字段（编号或名称，多个用逗号分隔），返回字段名列表。"""
        cands, types = self._candidates(kind)
        print("可选字段：")
        for i, c in enumerate(cands, 1):
            print(f"  {i}. {c}（{types[c]}）")
        while True:
            raw = ask(f"{prompt}（输入编号或字段名，多个用逗号分隔）")
            tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
            selected = []
            valid = True
            for token in tokens:
                if token.isdigit() and 1 <= int(token) <= len(cands):
                    name = cands[int(token) - 1]
                elif token in cands:
                    name = token
                else:
                    print(f"字段无效：'{token}'，请重新输入。")
                    valid = False
                    break
                if name not in selected:
                    selected.append(name)
            if not valid:
                continue
            if len(selected) < min_count:
                print(f"至少需要选择 {min_count} 个字段，请重新输入。")
                continue
            if max_count is not None and len(selected) > max_count:
                print(f"最多只能选择 {max_count} 个字段，请重新输入。")
                continue
            return selected

    def ask_column(self, prompt, kind=None):
        return self.ask_columns(prompt, kind, max_count=1)[0]

    def record(self, operation, summary, df=None):
        rid = self.history.add(operation, summary, df)
        print(f"已记录到操作历史（编号 {rid}）")

    def commit(self, operation, summary, new_df):
        """将处理结果设为当前数据，展示预览并记录历史。"""
        self.df = new_df
        print(f"操作完成：{summary}；当前数据 {len(new_df)} 行 × {len(new_df.columns)} 列")
        print_df(new_df, 5)
        self.record(operation, summary, new_df)

    def run_submenu(self, title, items):
        """通用子菜单循环。items: [(标签, 处理函数)]。输入 0 返回主菜单，输入 m 直接返回主菜单。"""
        while True:
            print(f"\n==== {title} ====")
            for i, (label, _) in enumerate(items, 1):
                print(f"  {i}. {label}")
            print("  0. 返回主菜单")
            print("  (在任意输入提示下输入 m 可直接返回主菜单)")
            choice = ask_int("请选择功能编号", min_val=0, max_val=len(items))
            if choice == 0:
                return
            self._run_action(items[choice - 1][1])

    def _run_action(self, action):
        try:
            action()
        except ReturnToMain:
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")

    # ------------------------------------------------ 数据导入
    def menu_import(self):
        self.run_submenu("数据导入", [
            ("选择并读取 Excel 文件", self.load_file),
            ("选择单个工作表导入", self.select_sheet),
            ("批量导入全部工作表", self.import_all),
            ("查看数据元数据", self.show_metadata),
            ("数据预览", self.preview),
        ])

    def load_file(self):
        path = data_importer.validate_excel_path(
            ask("请输入 Excel 文件路径(.xlsx/.xls)").strip('"'))
        names = data_importer.list_sheet_names(path)
        if not names:
            raise ValueError("该文件中没有工作表。")
        self.file_path = path
        self.sheet_names = names
        self.sheets = {}
        self.df = None
        self.current_sheet = None
        print(f"文件读取成功，共 {len(names)} 个工作表：")
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}")
        if len(names) == 1:
            self._activate(names[0])
        else:
            print("请使用【选择单个工作表导入】或【批量导入全部工作表】继续。")

    def _activate(self, name):
        self.require_file()
        if name not in self.sheets:
            self.sheets.update(data_importer.read_sheets(self.file_path, [name]))
        self.current_sheet = name
        self.df = self.sheets[name].copy()
        print(f"已导入工作表 '{name}'：{len(self.df)} 行 × {len(self.df.columns)} 列")

    def select_sheet(self):
        self.require_file()
        idx = ask_choice("请选择要导入的工作表", self.sheet_names)
        self._activate(self.sheet_names[idx])

    def import_all(self):
        self.require_file()
        self.sheets = data_importer.read_sheets(self.file_path, self.sheet_names)
        for name, df in self.sheets.items():
            print(f"  工作表 '{name}'：{len(df)} 行 × {len(df.columns)} 列")
        self.current_sheet = self.sheet_names[0]
        self.df = self.sheets[self.current_sheet].copy()
        print(f"已批量导入 {len(self.sheets)} 个工作表，当前使用 '{self.current_sheet}'。")

    def show_metadata(self):
        df = self.require_df()
        print(f"当前工作表：{self.current_sheet}  行数：{len(df)}  列数：{len(df.columns)}")
        print(data_importer.get_metadata(df).to_string(index=False))

    def preview(self):
        df = self.require_df()
        n = ask_int("请输入预览行数", default=10, min_val=1, max_val=1000)
        print_df(df, n)

    # ------------------------------------------------ 数据格式操作
    def menu_format(self):
        self.run_submenu("数据格式操作", [
            ("行转列（聚合后展开）", self.flow_row_to_column),
            ("列转行（单元格拆分为多行）", self.flow_split_rows),
            ("逐行合并为文本（分隔符/连接符/前后缀/文本标记）", self.flow_merge_rows),
            ("枚举值替换", self.flow_enum_replace),
            ("数值格式化", self.flow_numeric_format),
            ("日期标准化", self.flow_date_format),
            ("字符串处理", self.flow_string_process),
        ])

    def flow_row_to_column(self):
        df = self.require_df()
        keys = self.ask_columns("请选择聚合关键字段")
        pivot = self.ask_column("请选择要展开为列的字段")
        value = self.ask_column("请选择值字段")
        if pivot in keys or value in keys or pivot == value:
            raise ValueError("展开字段、值字段与聚合关键字段不能重复。")
        agg = _choose("请选择聚合方式", ROW_AGG)
        connector = ask("请输入中间连接符(无则输入空格后回车可视为默认)", default="_")
        prefix = ask("请输入列名前缀(无则直接回车)", allow_empty=True)
        suffix = ask("请输入列名后缀(无则直接回车)", allow_empty=True)
        result = dp.row_to_column(df, keys, pivot, value, agg, connector, prefix, suffix)
        self.commit("行转列", f"按 {keys} 聚合，展开字段 {pivot}，值字段 {value}", result)

    def flow_split_rows(self):
        df = self.require_df()
        col = self.ask_column("请选择要拆分的字段")
        delim = _choose("请选择分隔符", DELIMS)
        result = dp.split_column_to_rows(df, col, delim)
        self.commit("列转行(拆分)", f"字段 {col} 按分隔符拆分展开", result)

    def flow_merge_rows(self):
        df = self.require_df()
        cols = self.ask_columns("请选择要合并的字段")
        delim = _choose("请选择分隔符", FIXED_DELIMS)
        quote = _choose("请选择文本标记(引号)方式", QUOTES)
        prefix = ask("请输入前缀文本(无则直接回车)", allow_empty=True)
        suffix = ask("请输入后缀文本(无则直接回车)", allow_empty=True)
        include = ask_yes_no("是否在每项前加入字段名", default=False)
        connector = ask("请输入字段名与值之间的连接符", default="=") if include else ""
        new_col = ask("请输入新列名", default="合并结果")
        result = dp.merge_rows_to_text(df, cols, delimiter=delim, quote_mode=quote,
                                       prefix=prefix, suffix=suffix, connector=connector,
                                       include_names=include, new_column=new_col)
        self.commit("逐行合并", f"字段 {cols} 合并为列 {new_col}", result)

    def flow_enum_replace(self):
        df = self.require_df()
        col = self.ask_column("请选择要替换的字段")
        path = ask("请输入映射文件路径(csv/xlsx，第一列原值，第二列新值)").strip('"')
        mapping = dp.load_mapping_file(path)
        result = dp.replace_enum_values(df, col, mapping)
        changed = int((result[col].astype(str) != df[col].astype(str)).sum())
        self.commit("枚举值替换", f"字段 {col} 替换 {changed} 处", result)

    def flow_numeric_format(self):
        df = self.require_df()
        cols = self.ask_columns("请选择数值字段", kind="数值型")
        mode = _choose("请选择格式化方式", NUM_MODES)
        decimals = ask_int("请输入小数位数", default=2, min_val=0, max_val=10)
        result = dp.format_numeric(df, cols, decimals, mode)
        self.commit("数值格式化", f"字段 {cols}，方式 {mode}，{decimals} 位小数", result)

    def flow_date_format(self):
        df = self.require_df()
        col = self.ask_column("请选择日期字段")
        fmt = _choose("请选择日期格式", DATE_OPTS)
        if fmt == "custom":
            fmt = ask("请输入自定义日期格式(如 %Y/%m/%d)")
        result = dp.format_date(df, col, fmt)
        self.commit("日期标准化", f"字段 {col} 格式化为 {fmt}", result)

    def flow_string_process(self):
        df = self.require_df()
        cols = self.ask_columns("请选择要处理的字段")
        mode = _choose("请选择字符串处理方式", STR_OPTS)
        result = dp.format_strings(df, cols, mode)
        self.commit("字符串处理", f"字段 {cols}，方式 {mode}", result)

    # ------------------------------------------------ 数据内容清洗
    def menu_clean(self):
        self.run_submenu("数据内容清洗", [
            ("缺失值统计", self.flow_missing_stats),
            ("删除缺失值", self.flow_drop_missing),
            ("填充缺失值", self.flow_fill_missing),
            ("IQR 异常值检测", self.flow_iqr_detect),
            ("Z-score 标准化", self.flow_zscore),
            ("异常值标记或替换", self.flow_outlier_handle),
        ])

    def flow_missing_stats(self):
        df = self.require_df()
        stats = dp.missing_statistics(df)
        field = stats["field"].copy()
        field["缺失比例"] = field["缺失比例"].map(lambda x: f"{x:.2%}")
        print("按字段统计：")
        print(field.to_string(index=False))
        print("按记录统计：")
        for key, value in stats["record"].items():
            text = f"{value:.2%}" if key.endswith("比例") else value
            print(f"  {key}: {text}")
        self.record("缺失值统计", f"缺失记录 {stats['record']['含缺失值记录数']} 条", field)

    def flow_drop_missing(self):
        df = self.require_df()
        how = _choose("请选择删除规则", DROP_HOW)
        subset = None
        if ask_yes_no("是否仅针对部分字段判断缺失", default=False):
            subset = self.ask_columns("请选择用于判断缺失的字段")
        result = dp.drop_missing(df, how, subset)
        removed = len(df) - len(result)
        self.commit("删除缺失值", f"删除 {removed} 行", result)

    def flow_fill_missing(self):
        df = self.require_df()
        col = self.ask_column("请选择要填充的字段")
        method = _choose("请选择填充方式", FILL_OPTS)
        result = dp.handle_missing_values_fill(df, col, method)
        remaining = int(result[col].isna().sum())
        self.commit("填充缺失值", f"字段 {col} 使用 {method} 填充，剩余缺失 {remaining}", result)

    def flow_iqr_detect(self):
        df = self.require_df()
        col = self.ask_column("请选择数值字段", kind="数值型")
        series = analysis.numeric_series(df, col)
        lower, upper = analysis.outlier_bounds(series, "iqr")
        outliers = analysis.detect_outliers_iqr(df, col)
        print(f"IQR 下界：{lower:.4f}，上界：{upper:.4f}；异常值 {len(outliers)} 条")
        if len(outliers):
            print_df(outliers, 20)
        self.record("IQR异常检测", f"字段 {col} 检出异常 {len(outliers)} 条",
                    outliers if len(outliers) else None)

    def flow_zscore(self):
        df = self.require_df()
        col = self.ask_column("请选择数值字段", kind="数值型")
        threshold = ask_float("请输入 Z-score 阈值", default=3.0, min_val=0.1)
        result = dp.zscore_transform(df, col, threshold)
        self.commit("Z-score标准化", f"字段 {col}，阈值 {threshold}", result)

    def flow_outlier_handle(self):
        df = self.require_df()
        col = self.ask_column("请选择数值字段", kind="数值型")
        method = _choose("请选择检测方法", OUTLIER_METHODS)
        strategy = _choose("请选择处理方式", OUTLIER_STRATEGIES)
        threshold = 3.0
        if method == "zscore":
            threshold = ask_float("请输入 Z-score 阈值", default=3.0, min_val=0.1)
        if strategy == "mark":
            result = dp.mark_outliers(df, col, method, threshold)
        else:
            result = dp.replace_outliers(df, col, method, strategy, threshold)
        self.commit("异常值处理", f"字段 {col}，方法 {method}，处理 {strategy}", result)

    # ------------------------------------------------ 统计分析
    def menu_stats(self):
        self.run_submenu("统计分析", [
            ("描述性统计", self.flow_descriptive),
            ("数据分布分析（频数分布）", self.flow_distribution),
            ("字段间相关系数", self.flow_correlation),
        ])

    def flow_descriptive(self):
        df = self.require_df()
        col = self.ask_column("请选择要统计的字段")
        stats = analysis.get_descriptive_stats(df, col)
        frame = stats_to_frame(stats)
        print(frame.to_string(index=False))
        self.record("描述性统计", f"字段 {col}", frame)

    def flow_distribution(self):
        df = self.require_df()
        col = self.ask_column("请选择数值字段", kind="数值型")
        bins = ask_int("请输入分箱数量", default=10, min_val=2, max_val=200)
        method = _choose("请选择分箱方式", DIST_OPTS)
        table = analysis.frequency_distribution(df, col, bins, method)
        print_df(table, 50)
        self.record("频数分布", f"字段 {col}，{bins} 箱，{method}", table)

    def flow_correlation(self):
        df = self.require_df()
        cols = self.ask_columns("请选择至少两个数值字段", kind="数值型", min_count=2)
        method = _choose("请选择相关系数方法", CORR_OPTS)
        corr = analysis.correlation_matrix(df, cols, method)
        print(corr.to_string())
        self.record("相关系数", f"字段 {cols}，方法 {method}", corr.reset_index())

    # ------------------------------------------------ 数据拆分与导出
    def menu_export(self):
        self.run_submenu("数据拆分与导出", [
            ("按字段拆分并导出 Excel", self.flow_export_excel),
            ("批量导出 CSV", self.flow_export_csv),
        ])

    def flow_export_excel(self):
        df = self.require_df()
        col = self.ask_column("请选择用于拆分的字段")
        groups = exporter.split_by_column(df, col)
        print(f"共拆分为 {len(groups)} 组：{', '.join(groups.keys())}")
        out_dir = ask("请输入输出目录", default="output")
        base = ask("请输入文件名前缀", default=self._base_name())
        transform = None
        if ask_yes_no("是否应用格式化规则（去除文本首尾空格，数值保留2位小数）", default=True):
            transform = exporter.build_format_transform(2)
        results = exporter.export_split_excel(groups, out_dir, base, transform)
        for name, (path, sheet) in zip(groups.keys(), results):
            note = "" if sheet == name else f"（字段值 '{name}' 不是合法工作表名，已改为 '{sheet}'）"
            print(f"  已导出：{path}，工作表：{sheet} {note}")
        self.record("拆分导出Excel", f"字段 {col}，共 {len(results)} 个文件", None)

    def flow_export_csv(self):
        df = self.require_df()
        if ask_yes_no("是否按字段拆分后导出", default=False):
            col = self.ask_column("请选择用于拆分的字段")
            groups = exporter.split_by_column(df, col)
        else:
            groups = {"全部数据": df}
        out_dir = ask("请输入输出目录", default="output")
        base = ask("请输入文件名前缀", default=self._base_name())
        encoding = _choose("请选择文件编码", ENCODINGS)
        sep = _choose("请选择字段分隔符", CSV_SEPS)
        transform = None
        if ask_yes_no("是否应用格式化规则（去除文本首尾空格，数值保留2位小数）", default=True):
            transform = exporter.build_format_transform(2)
        paths = exporter.export_split_csv(groups, out_dir, base, encoding, sep, transform)
        for path in paths:
            print(f"  已导出：{path}")
        self.record("批量导出CSV", f"共 {len(paths)} 个文件", None)

    # ------------------------------------------------ 操作历史
    def menu_history(self):
        self.run_submenu("操作历史", [
            ("查看历史记录列表", self.show_history),
            ("查看某条历史结果数据", self.show_history_result),
            ("加载历史结果为当前数据", self.load_history_result),
            ("保存当前数据为历史结果", self.save_current_to_history),
        ])

    def show_history(self):
        records = self.history.list_records()
        if not records:
            print("暂无历史记录。")
            return
        for r in records:
            flag = "（含数据）" if r.get("file") else ""
            print(f"  [{r['id']}] {r['time']}  {r['operation']}  {r['summary']} {flag}")

    def _ask_record_id(self):
        rid = ask_int("请输入历史记录编号", min_val=1)
        self.history.get_record(rid)
        return rid

    def show_history_result(self):
        rid = self._ask_record_id()
        df = self.history.load_result(rid)
        print_df(df, ask_int("请输入显示行数", default=10, min_val=1, max_val=1000))

    def load_history_result(self):
        rid = self._ask_record_id()
        df = self.history.load_result(rid)
        self.df = df
        self.current_sheet = f"历史结果#{rid}"
        print(f"已加载历史结果 {rid} 为当前数据：{len(df)} 行 × {len(df.columns)} 列")

    def save_current_to_history(self):
        df = self.require_df()
        summary = ask("请输入备注", default="手动保存的数据")
        self.record("手动保存", summary, df)


MAIN_LABELS = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "操作历史"]


def run():
    """程序主循环：显示主菜单并分发到各功能模块。"""
    app = App()
    handlers = [app.menu_import, app.menu_format, app.menu_clean,
                app.menu_stats, app.menu_export, app.menu_history]
    print("欢迎使用命令行数据预处理与分析工具")
    while True:
        print("\n========== 主菜单 ==========")
        for i, label in enumerate(MAIN_LABELS, 1):
            print(f"  {i}. {label}")
        print("  0. 退出程序")
        try:
            choice = ask_int("请选择功能编号", min_val=0, max_val=len(MAIN_LABELS))
            if choice == 0:
                print("感谢使用，再见！")
                return
            handlers[choice - 1]()
        except ReturnToMain:
            continue
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
            return
        except Exception as exc:
            print(f"操作失败：{exc}")
