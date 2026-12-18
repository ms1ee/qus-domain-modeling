"""Interactive command-line menu system and application state management."""
import os

import pandas as pd

import analysis
import data_io
import data_processor
import splitter
from data_io import DATA_TYPE_LABELS, DataImportError
from history import OperationHistory, load_result, save_result
from models import FormattingRule, TransformationOperation
from utils import (
    InputCancelled,
    NavigationRequest,
    parse_index_list,
    print_title,
    prompt_choice,
    prompt_int,
    prompt_nonempty,
    prompt_optional,
    prompt_yes_no,
    read_line,
)

DATE_FORMAT_OPTIONS = [
    ("%Y-%m-%d", "2024-01-31（%Y-%m-%d）"),
    ("%Y/%m/%d", "2024/01/31（%Y/%m/%d）"),
    ("%Y年%m月%d日", "2024年01月31日（%Y年%m月%d日）"),
    ("%Y%m%d", "20240131（%Y%m%d）"),
]


class App:
    """Command-line application: holds session state and drives all menus."""

    MAIN_ITEMS = [
        ("1", "数据导入"),
        ("2", "数据格式操作"),
        ("3", "数据内容清洗"),
        ("4", "统计分析"),
        ("5", "数据拆分与导出"),
        ("6", "操作历史"),
        ("0", "退出程序"),
    ]

    def __init__(self, results_dir=None):
        self.results_dir = results_dir or os.path.join(os.getcwd(), "results")
        self.data_file = None
        self.sheets = {}
        self.current_sheet = None
        self.working = None
        self.last_result = None
        self.rule = FormattingRule()
        self.history = OperationHistory(max_entries=100)
        self.handlers = {
            "1": self.menu_import,
            "2": self.menu_format,
            "3": self.menu_clean,
            "4": self.menu_stats,
            "5": self.menu_split,
            "6": self.menu_history,
        }

    # ------------------------------------------------------------ main loop

    def run(self):
        print("欢迎使用命令行数据预处理与分析工具")
        target = None
        while True:
            try:
                if target is None:
                    target = self.read_main_choice()
                if target == "0":
                    break
                if target == "main":
                    target = None
                    continue
                handler = self.handlers.get(target)
                if handler is None:
                    print("输入错误：未知的功能编号。")
                    target = None
                    continue
                handler()
                target = None
            except NavigationRequest as nav:
                target = nav.target
            except InputCancelled:
                print("\n输入已结束，程序退出。")
                break
        print("感谢使用，再见！")

    def read_main_choice(self):
        print_title("主菜单")
        print(self.status_text())
        for key, label in self.MAIN_ITEMS:
            print(f"  {key}. {label}")
        print("  提示：输入 ::编号 可直接切换功能（如 ::3），::m 返回主菜单，::q 退出程序")
        return prompt_choice("请选择功能编号：", [key for key, _ in self.MAIN_ITEMS])

    def status_text(self):
        if self.working is None:
            return "当前数据：未导入"
        name = self.data_file.file_name if self.data_file else "（历史结果）"
        return (f"当前数据：{name} | 工作表：{self.current_sheet} | "
                f"{self.working.shape[0]} 行 × {self.working.shape[1]} 列")

    def run_submenu(self, title, actions):
        while True:
            print_title(title)
            for index, (label, _) in enumerate(actions, 1):
                print(f"  {index}. {label}")
            print("  0. 返回主菜单")
            print("  提示：输入 ::编号 可直接切换功能，::m 返回主菜单，::q 退出程序")
            keys = [str(i) for i in range(0, len(actions) + 1)]
            choice = prompt_choice("请选择功能编号：", keys)
            if choice == "0":
                return
            self.run_action(actions[int(choice) - 1][1])

    def run_action(self, action):
        try:
            action()
        except (NavigationRequest, InputCancelled):
            raise
        except Exception as exc:
            print(f"操作失败：{exc}")

    # ------------------------------------------------------------ helpers

    def require_data(self):
        if self.working is None:
            print("提示：请先在【数据导入】中导入数据文件。")
            return False
        return True

    def selectable_columns(self, numeric_only=False):
        columns = list(self.working.columns)
        if numeric_only:
            columns = [c for c in columns
                       if pd.api.types.is_numeric_dtype(self.working[c])
                       and not pd.api.types.is_bool_dtype(self.working[c])]
        if not columns:
            raise ValueError("当前数据中没有符合条件的字段。")
        return columns

    def _print_columns(self, columns):
        print("可选字段：")
        for index, column in enumerate(columns, 1):
            print(f"  {index}. {column}")

    def select_column(self, prompt, numeric_only=False):
        columns = self.selectable_columns(numeric_only)
        self._print_columns(columns)
        index = prompt_int(f"{prompt}（请输入编号 1-{len(columns)}）：", 1, len(columns))
        return columns[index - 1]

    def select_columns(self, prompt, numeric_only=False, min_count=1):
        columns = self.selectable_columns(numeric_only)
        self._print_columns(columns)
        while True:
            raw = read_line(f"{prompt}（多个编号用逗号分隔）：")
            try:
                indexes = parse_index_list(raw, len(columns))
            except ValueError as exc:
                print(f"输入错误：{exc}")
                continue
            if len(indexes) < min_count:
                print(f"输入错误：至少需要选择 {min_count} 个字段。")
                continue
            return [columns[i - 1] for i in indexes]

    def choose_option(self, title, options):
        print(title)
        for index, (_, label) in enumerate(options, 1):
            print(f"  {index}. {label}")
        index = prompt_int("请输入编号：", 1, len(options))
        return options[index - 1][0]

    def finish_operation(self, op_type, result, apply_to_working=True):
        """Preview a result, optionally apply it to working data, and optionally save it."""
        print_title("处理结果预览（前5行）")
        print(result.head(5).to_string(index=False))
        self.last_result = result
        if apply_to_working and prompt_yes_no("是否将该结果设为当前工作数据？", default=True):
            self.working = result.reset_index(drop=True)
            print("已更新当前工作数据。")
        saved_path = ""
        if prompt_yes_no("是否将结果保存为 Excel 文件？", default=False):
            saved_path = save_result(result, self.results_dir, op_type)
            print(f"结果已保存：{saved_path}")
        self.history.add(op_type, saved_path)

    # ------------------------------------------------------------ menu 1: import

    def menu_import(self):
        self.run_submenu("数据导入", [
            ("导入 Excel 文件（选择工作表或批量导入）", self.action_import_file),
            ("查看当前数据元信息（字段名、数据类型、缺失比例）", self.action_show_metadata),
            ("数据预览（前 N 行）", self.action_preview),
            ("切换当前工作表", self.action_switch_sheet),
        ])

    def action_import_file(self):
        path_text = prompt_nonempty("请输入数据文件路径（.xlsx/.xls）：")
        try:
            data_file = data_io.open_data_file(path_text)
            all_sheets = data_io.load_all_sheets(data_file)
        except DataImportError as exc:
            print(f"导入失败：{exc}")
            return
        worksheets = data_io.list_worksheets(all_sheets)
        print_title("工作表列表")
        table = pd.DataFrame({
            "编号": range(1, len(worksheets) + 1),
            "工作表": [w.name for w in worksheets],
            "行数": [w.row_count for w in worksheets],
            "列数": [w.column_count for w in worksheets],
        })
        print(table.to_string(index=False))
        count = len(worksheets)
        while True:
            raw = prompt_nonempty("请输入要导入的工作表编号（多个用逗号分隔，输入 all 批量导入全部）：")
            if raw.lower() == "all":
                indexes = list(range(1, count + 1))
                break
            try:
                indexes = parse_index_list(raw, count)
                break
            except ValueError as exc:
                print(f"输入错误：{exc}")
        names = [worksheets[i - 1].name for i in indexes]
        self.data_file = data_file
        self.sheets = {name: all_sheets[name] for name in names}
        self.current_sheet = names[0]
        self.working = self.sheets[names[0]].copy()
        print(f"已导入 {len(names)} 个工作表：{'、'.join(names)}")
        print(f"当前工作表：{self.current_sheet}")
        self.history.add("数据导入", "")

    def action_show_metadata(self):
        if not self.require_data():
            return
        fields = data_io.get_field_metadata(self.working)
        table = pd.DataFrame({
            "字段名": [f.name for f in fields],
            "数据类型": [DATA_TYPE_LABELS[f.data_type] for f in fields],
            "缺失比例": [f"{f.missing_proportion:.2%}" for f in fields],
        })
        print_title(f"工作表【{self.current_sheet}】元信息（{self.working.shape[0]} 行 × {self.working.shape[1]} 列）")
        print(table.to_string(index=False))

    def action_preview(self):
        if not self.require_data():
            return
        n = prompt_int("请输入预览行数 N（1-1000，默认10）：", 1, 1000, default=10)
        print_title(f"数据预览（前 {n} 行）")
        print(data_io.preview_rows(self.working, n).to_string(index=False))

    def action_switch_sheet(self):
        if len(self.sheets) < 2:
            print("提示：当前仅导入了一个工作表。")
            return
        names = list(self.sheets)
        print("可切换的工作表：")
        for index, name in enumerate(names, 1):
            print(f"  {index}. {name}")
        index = prompt_int("请输入工作表编号：", 1, len(names))
        self.sheets[self.current_sheet] = self.working
        self.current_sheet = names[index - 1]
        self.working = self.sheets[self.current_sheet]
        print(f"已切换到工作表：{self.current_sheet}")

    # ------------------------------------------------------------ menu 2: format

    def menu_format(self):
        self.run_submenu("数据格式操作", [
            ("行列转换（行转列 / 逐行转换）", self.action_transform),
            ("枚举值替换（使用映射表）", self.action_mapping),
            ("数值格式化（小数位数 / 百分比 / 科学计数法）", self.action_numeric),
            ("日期标准化", self.action_date),
            ("字符串处理（大小写 / 去空格 / 特殊字符过滤）", self.action_string),
        ])

    def action_transform(self):
        if not self.require_data():
            return
        mode = self.choose_option("请选择转换模式：", [
            ("row_to_column", "行转列（按键字段聚合值字段）"),
            ("column_to_row", "逐行转换（每行多个字段合并为一段文本）"),
        ])
        delimiter = prompt_optional("请输入分隔符（直接回车默认为逗号 ,）：", default=",")
        connector = prompt_optional("请输入中间连接符（可留空）：", default="")
        prefix = prompt_optional("请输入前缀文本（可留空）：", default="")
        suffix = prompt_optional("请输入后缀文本（可留空）：", default="")
        if mode == "row_to_column":
            key = self.select_column("请选择聚合键字段")
            value = self.select_column("请选择值字段")
            operation = TransformationOperation(mode, delimiter, connector, prefix, suffix)
            result = data_processor.row_to_column(self.working, key, value, operation)
        else:
            marking = self.choose_option("请选择文本标记方式：", [
                ("none", "不加标记"),
                ("single", "单引号 '"),
                ("double", '双引号 "'),
            ])
            columns = self.select_columns("请选择参与转换的字段")
            operation = TransformationOperation(mode, delimiter, connector, prefix, suffix, marking)
            result = data_processor.column_to_row(self.working, columns, operation)
        self.finish_operation("行列转换", result)

    def action_mapping(self):
        if not self.require_data():
            return
        path = prompt_nonempty("请输入映射表文件路径（.csv/.xlsx/.xls，前两列为原值与替换值）：")
        mapping = data_processor.load_mapping_table(path)
        column = self.select_column("请选择需要替换枚举值的字段")
        result = data_processor.apply_mapping(self.working, column, mapping)
        self.rule.mapping_file_path = data_io.normalize_path(path)
        print(f"已加载映射关系 {len(mapping)} 条。")
        self.finish_operation("枚举值替换", result)

    def action_numeric(self):
        if not self.require_data():
            return
        columns = self.select_columns("请选择数值字段", numeric_only=True)
        places = prompt_int("请输入小数位数（0-10，默认2）：", 0, 10, default=2)
        number_format = self.choose_option("请选择数值显示格式：", [
            ("decimal", "普通小数"),
            ("percent", "百分比"),
            ("scientific", "科学计数法"),
        ])
        result = data_processor.format_numeric(self.working, columns, places, number_format)
        self.rule.decimal_places = places
        self.rule.number_format = number_format
        self.finish_operation("数值格式化", result)

    def action_date(self):
        if not self.require_data():
            return
        columns = self.select_columns("请选择日期字段")
        date_format = self.choose_option("请选择目标日期格式：", DATE_FORMAT_OPTIONS)
        result = data_processor.standardize_dates(self.working, columns, date_format)
        self.rule.date_format = date_format
        self.finish_operation("日期标准化", result)

    def action_string(self):
        if not self.require_data():
            return
        columns = self.select_columns("请选择字符串字段")
        mode = self.choose_option("请选择字符串处理方式：", [
            ("upper", "转为大写"),
            ("lower", "转为小写"),
            ("title", "首字母大写"),
            ("trim", "去除首尾空格并合并中间空格"),
            ("remove_spaces", "去除所有空格"),
            ("filter_special", "过滤特殊字符（保留字母、数字、汉字）"),
        ])
        result = data_processor.process_strings(self.working, columns, mode)
        self.rule.string_processing_mode = mode
        self.finish_operation("字符串处理", result)

    # ------------------------------------------------------------ menu 3: clean

    def menu_clean(self):
        self.run_submenu("数据内容清洗", [
            ("缺失值统计（按字段与记录维度）", self.action_missing_stats),
            ("缺失值处理（删除或填充）", self.action_missing_handle),
            ("异常值检测（IQR）与处理", self.action_outliers),
            ("Z-score 标准化转换", self.action_zscore),
        ])

    def action_missing_stats(self):
        if not self.require_data():
            return
        stats = data_processor.missing_statistics(self.working)
        print_title("字段维度缺失统计")
        print(stats["fields"].to_string(index=False))
        print(f"\n数据整体缺失比例：{stats['overall_ratio']:.2%}")
        print_title("记录维度缺失统计（最多显示前20条含缺失值的记录）")
        records = stats["records"]
        if records.empty:
            print("不存在含缺失值的记录。")
        else:
            print(records.head(20).to_string(index=False))
            print(f"含缺失值的记录共 {len(records)} 条。")
        self.history.add("缺失值统计", "")

    def action_missing_handle(self):
        if not self.require_data():
            return
        choice = self.choose_option("请选择缺失值处理方式：", [
            ("any_row", "删除含有任意缺失值的记录"),
            ("field_rows", "删除指定字段为缺失的记录"),
            ("drop_field", "删除指定字段"),
            ("fill", "填充指定字段的缺失值"),
        ])
        if choice == "any_row":
            result = data_processor.delete_missing_values(self.working, "any_row")
        elif choice == "field_rows":
            column = self.select_column("请选择字段")
            result = data_processor.delete_missing_values(self.working, "field_rows", column)
        elif choice == "drop_field":
            column = self.select_column("请选择要删除的字段")
            result = data_processor.delete_missing_values(self.working, "drop_field", column)
        else:
            column = self.select_column("请选择需要填充的字段")
            method = self.choose_option("请选择填充方法：", [
                ("mean", "均值（数值型）"),
                ("median", "中位数（数值型）"),
                ("mode", "众数"),
                ("ffill", "前向填充"),
                ("bfill", "后向填充"),
                ("constant", "指定常量"),
            ])
            if method == "constant":
                value = prompt_nonempty("请输入填充常量：")
                result = data_processor.fill_missing_with_value(self.working, column, value)
            else:
                result = data_processor.handle_missing_values_fill(self.working, column, method)
        self.finish_operation("缺失值处理", result)

    def action_outliers(self):
        if not self.require_data():
            return
        column = self.select_column("请选择数值字段", numeric_only=True)
        values = pd.to_numeric(self.working[column], errors="coerce")
        lower, upper = analysis.iqr_bounds(values.dropna())
        outliers = analysis.detect_outliers_iqr(self.working, column)
        print(f"IQR 判定区间：[{lower:.4f}, {upper:.4f}]")
        print(f"异常值数量：{len(outliers)}")
        if outliers.empty:
            print("未发现异常值。")
            self.history.add("异常值检测", "")
            return
        print_title("异常值记录（前10条）")
        print(outliers.head(10).to_string())
        handling = self.choose_option("请选择异常值处理方式：", [
            ("mark", "仅标记（新增是否异常标记列）"),
            ("clip", "截尾（替换为上下界）"),
            ("median", "替换为中位数"),
            ("nan", "替换为空值"),
        ])
        if handling == "mark":
            result = analysis.mark_outliers(self.working, column)
        else:
            result = analysis.replace_outliers(self.working, column, handling)
        self.finish_operation("异常值处理", result)

    def action_zscore(self):
        if not self.require_data():
            return
        column = self.select_column("请选择数值字段", numeric_only=True)
        result, mean, std = analysis.zscore_normalize(self.working, column)
        print(f"均值：{mean:.6f}，标准差：{std:.6f}")
        print(f"已生成新列：{column}{analysis.ZSCORE_SUFFIX}")
        self.finish_operation("Z-score标准化", result)

    # ------------------------------------------------------------ menu 4: stats

    def menu_stats(self):
        self.run_submenu("统计分析", [
            ("描述性统计（数值字段 / 分类字段）", self.action_descriptive),
            ("频数分布（等宽 / 等频分箱）", self.action_distribution),
            ("字段相关系数（Pearson / Spearman）", self.action_correlation),
        ])

    def action_descriptive(self):
        if not self.require_data():
            return
        column = self.select_column("请选择要统计的字段")
        stats = analysis.get_descriptive_stats(self.working, column)
        print_title(f"字段【{column}】描述性统计")
        if "quartiles" in stats:
            rows = [
                ("均值", stats["mean"]),
                ("中位数", stats["median"]),
                ("标准差", stats["std"]),
                ("极差", stats["range"]),
                ("25%分位数(Q1)", stats["quartiles"]["25%"]),
                ("75%分位数(Q3)", stats["quartiles"]["75%"]),
            ]
            print(pd.DataFrame(rows, columns=["指标", "数值"]).to_string(index=False))
        else:
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [stats["frequencies"][key] for key in stats["counts"]],
            })
            print(table.to_string(index=False))
            print(f"众数：{stats['mode']}")
            print(f"唯一值数量：{stats['unique_count']}")
        self.history.add("描述性统计", "")

    def action_distribution(self):
        if not self.require_data():
            return
        column = self.select_column("请选择数值字段", numeric_only=True)
        method = self.choose_option("请选择分箱方式：", [
            ("width", "等宽分箱"),
            ("frequency", "等频分箱"),
        ])
        bins = prompt_int("请输入分箱数量（2-100，默认10）：", 2, 100, default=10)
        table = analysis.frequency_distribution(self.working, column, method, bins)
        print_title(f"字段【{column}】频数分布")
        self.finish_operation("频数分布", table, apply_to_working=False)

    def action_correlation(self):
        if not self.require_data():
            return
        columns = self.select_columns("请选择数值字段（至少两个）", numeric_only=True, min_count=2)
        method = self.choose_option("请选择相关系数方法：", [
            ("pearson", "Pearson 相关系数"),
            ("spearman", "Spearman 秩相关系数"),
        ])
        matrix = analysis.correlation_matrix(self.working, columns, method)
        matrix = matrix.round(4).reset_index().rename(columns={"index": "字段"})
        print_title(f"相关系数矩阵（{method}）")
        print(matrix.to_string(index=False))
        self.finish_operation("相关系数", matrix, apply_to_working=False)

    # ------------------------------------------------------------ menu 5: split

    def menu_split(self):
        self.run_submenu("数据拆分与导出", [
            ("查看拆分分组统计", self.action_split_preview),
            ("按分类字段拆分并导出为独立 Excel 文件", self.action_split_export),
        ])

    def action_split_preview(self):
        if not self.require_data():
            return
        field = self.select_column("请选择拆分依据的分类字段")
        groups = splitter.split_by_field(self.working, field)
        table = pd.DataFrame({
            "分组（工作表名）": list(groups.keys()),
            "行数": [len(g) for g in groups.values()],
        })
        print(table.to_string(index=False))

    def action_split_export(self):
        if not self.require_data():
            return
        field = self.select_column("请选择拆分依据的分类字段")
        group_count = len(splitter.split_by_field(self.working, field))
        print(f"该字段将拆分为 {group_count} 个独立 Excel 文件。")
        directory = prompt_optional(f"请输入导出目录（直接回车默认为 {self.results_dir}）：",
                                    default=self.results_dir)
        use_rule = prompt_yes_no("导出时是否应用已配置的格式化规则？", default=False)
        rule = self.rule if use_rule else None
        exports = splitter.export_split_files(self.working, field, directory, rule)
        table = pd.DataFrame({
            "文件名": [e.file_name for e in exports],
            "工作表名": [e.sheet_name for e in exports],
            "已应用格式化": ["是" if e.formatting_applied else "否" for e in exports],
        })
        print_title("导出结果")
        print(table.to_string(index=False))
        print(f"导出目录：{os.path.abspath(directory)}")
        self.history.add("数据拆分导出", os.path.abspath(directory))

    # ------------------------------------------------------------ menu 6: history

    def menu_history(self):
        self.run_submenu("操作历史", [
            ("查看操作历史记录", self.action_view_history),
            ("保存操作历史到文件", self.action_save_history),
            ("加载操作历史文件", self.action_load_history),
            ("查看 / 加载历史结果文件", self.action_show_result),
        ])

    def action_view_history(self):
        entries = self.history.entries()
        if not entries:
            print("暂无操作历史记录。")
            return
        table = pd.DataFrame({
            "序号": range(1, len(entries) + 1),
            "时间": [e.timestamp.strftime("%Y-%m-%d %H:%M:%S") for e in entries],
            "操作类型": [e.operation_type for e in entries],
            "结果路径": [e.result_path or "无" for e in entries],
        })
        print(table.to_string(index=False))

    def action_save_history(self):
        default_path = os.path.join(self.results_dir, "operation_history.json")
        path = prompt_optional(f"请输入保存路径（直接回车默认为 {default_path}）：", default=default_path)
        saved = self.history.save(path)
        print(f"操作历史已保存：{os.path.abspath(saved)}")

    def action_load_history(self):
        path = prompt_nonempty("请输入历史文件路径（.json）：")
        count = self.history.load(data_io.normalize_path(path))
        print(f"已加载 {count} 条操作历史记录。")

    def action_show_result(self):
        entries = self.history.entries()
        with_files = [(i, e) for i, e in enumerate(entries, 1) if e.result_path]
        if not with_files:
            print("暂无可查看的历史结果文件。")
            return
        table = pd.DataFrame({
            "序号": [i for i, _ in with_files],
            "操作类型": [e.operation_type for _, e in with_files],
            "结果路径": [e.result_path for _, e in with_files],
        })
        print(table.to_string(index=False))
        valid = [str(i) for i, _ in with_files]
        index = int(prompt_choice("请输入要查看的历史记录序号：", valid))
        entry = entries[index - 1]
        result = load_result(entry.result_path)
        rows = prompt_int("请输入预览行数（默认10）：", 1, 1000, default=10)
        print_title(f"历史结果预览：{os.path.basename(entry.result_path)}")
        print(result.head(rows).to_string(index=False))
        if prompt_yes_no("是否将该历史结果加载为当前工作数据？", default=False):
            self.working = result.reset_index(drop=True)
            self.current_sheet = f"历史结果({os.path.basename(entry.result_path)})"
            print("已加载为当前工作数据。")
