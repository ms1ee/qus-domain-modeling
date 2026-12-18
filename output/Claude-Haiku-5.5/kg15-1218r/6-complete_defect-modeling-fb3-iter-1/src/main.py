"""Command-line entry point: interactive menu system for the data preprocessing and analysis tool."""

import os
from dataclasses import asdict

import pandas as pd

import analysis
import data_processor
import excel_io
import export
import formatting
import transform
from formatting import FormattingRule
from history import Session
from utils import (
    MenuSwitch,
    UserCancel,
    ask_choice,
    ask_columns,
    ask_column,
    ask_existing_file,
    ask_int,
    ask_multi_choice,
    ask_text,
    ask_yes_no,
    print_df,
    print_error,
    print_info,
    print_title,
    read_menu_choice,
)

MAIN_MENU = ["数据导入", "数据格式操作", "数据内容清洗", "统计分析", "数据拆分与导出", "历史记录"]


class App:
    def __init__(self):
        self.session = Session()
        self.excel_info = None
        self.datasets = {}
        self.active = None
        self.rule = FormattingRule()
        self.preview_rows = 5
        self.handlers = [
            self.menu_import,
            self.menu_format,
            self.menu_clean,
            self.menu_stats,
            self.menu_export,
            self.menu_history,
        ]

    # ------------------------------------------------------------------ state helpers
    def require_data(self):
        if self.active is None or self.active not in self.datasets:
            raise ValueError("当前没有可用数据，请先在【数据导入】中导入工作表。")
        return self.datasets[self.active]

    def require_excel(self):
        if self.excel_info is None:
            raise ValueError("请先打开 Excel 文件。")
        return self.excel_info

    def set_data(self, df, operation):
        self.datasets[self.active] = df
        self.session.log(operation)

    def add_dataset(self, name, df):
        base = name
        index = 1
        while name in self.datasets:
            name = f"{base}_{index}"
            index += 1
        self.datasets[name] = df
        self.active = name
        return name

    def describe_state(self):
        if self.active is None:
            return "当前数据：未导入"
        df = self.datasets[self.active]
        return f"当前数据：{self.active}（{len(df)} 行 × {df.shape[1]} 列）"

    # ------------------------------------------------------------------ menu framework
    def run_submenu(self, title, actions):
        while True:
            print_title(title)
            print(self.describe_state())
            for i, (label, _) in enumerate(actions, 1):
                print(f"  {i}. {label}")
            print("  0. 返回主菜单")
            print("  提示：输入 #编号 可直接切换到其他主功能（如 #3），输入 ! 可取消当前操作。")
            choice = read_menu_choice(len(actions), switch_max=len(MAIN_MENU))
            if choice == 0:
                return
            try:
                actions[choice - 1][1]()
            except MenuSwitch:
                raise
            except UserCancel:
                print_info("已取消当前操作。")
            except Exception as exc:
                print_error(str(exc))

    def run(self):
        print_title("命令行数据预处理与分析工具")
        pending = None
        while True:
            try:
                if pending is None:
                    print_title("主菜单")
                    print(self.describe_state())
                    for i, item in enumerate(MAIN_MENU, 1):
                        print(f"  {i}. {item}")
                    print("  0. 退出程序")
                    choice = read_menu_choice(len(MAIN_MENU))
                else:
                    choice, pending = pending, None
                if choice == 0:
                    break
                self.handlers[choice - 1]()
            except MenuSwitch as switch:
                pending = switch.target
            except UserCancel:
                print_info("已取消当前操作。")
            except Exception as exc:
                print_error(str(exc))
        self.shutdown()

    def shutdown(self):
        if self.session.records:
            try:
                path = self.session.save_history()
                print_info(f"操作历史已保存至：{path}")
            except Exception as exc:
                print_error(f"保存操作历史失败：{exc}")
        print_info("感谢使用，再见！")

    # ================================================================== 1. 数据导入
    def menu_import(self):
        self.run_submenu("数据导入", [
            ("打开 Excel 文件并查看工作表信息", self.action_open_file),
            ("选择单个工作表导入", self.action_select_sheet),
            ("批量导入多个工作表", self.action_batch_import),
            ("切换当前工作表", self.action_switch_sheet),
            ("查看数据元数据（字段/类型/缺失比例）", self.action_metadata),
            ("数据预览（前 N 行）", self.action_preview),
        ])

    def action_open_file(self):
        path = ask_existing_file("请输入 Excel 文件路径（.xlsx/.xls，输入 ! 取消）：")
        info = excel_io.open_excel_file(path)
        self.excel_info = info
        self.datasets = {}
        self.active = None
        print_info(f"文件格式：{info.format}，工作表数量：{info.sheet_count}")
        for i, name in enumerate(info.sheet_names, 1):
            print(f"  {i}. {name}")
        self.session.log("打开Excel文件", path)

    def action_select_sheet(self):
        info = self.require_excel()
        name = ask_choice("请选择要导入的工作表：", info.sheet_names)
        df = excel_io.read_worksheet(info.file_path, name)
        self.datasets = {name: df}
        self.active = name
        ws = excel_io.get_worksheet_info(name, df)
        print_info(f"已导入工作表 {ws.name}：{ws.row_count} 行 × {ws.column_count} 列")
        self.session.log("导入工作表", name)

    def action_batch_import(self):
        info = self.require_excel()
        names = ask_multi_choice("请选择要批量导入的工作表", info.sheet_names)
        frames = excel_io.read_worksheets(info.file_path, names)
        self.datasets = frames
        self.active = names[0]
        for name in names:
            ws = excel_io.get_worksheet_info(name, frames[name])
            print_info(f"  {ws.name}：{ws.row_count} 行 × {ws.column_count} 列")
        print_info(f"已批量导入 {len(names)} 个工作表，当前工作表为：{self.active}")
        self.session.log("批量导入工作表", ", ".join(names))

    def action_switch_sheet(self):
        if not self.datasets:
            raise ValueError("当前没有已导入的工作表。")
        name = ask_choice("请选择要切换到的工作表：", list(self.datasets))
        self.active = name
        print_info(f"已切换到工作表：{name}")

    def action_metadata(self):
        df = self.require_data()
        print_info(f"工作表：{self.active}，{len(df)} 行 × {df.shape[1]} 列")
        print_df(excel_io.get_metadata_table(df), max_rows=500)

    def action_preview(self):
        df = self.require_data()
        n = ask_int(f"请输入预览行数 N（1-1000，默认 {self.preview_rows}）：", 1, 1000, default=self.preview_rows)
        self.preview_rows = n
        print_df(excel_io.preview_data(df, n), max_rows=n)

    # ================================================================== 2. 数据格式操作
    def menu_format(self):
        self.run_submenu("数据格式操作", [
            ("行列转换（行转列 / 列转行）", self.action_transform),
            ("枚举值替换（映射表）", self.action_mapping),
            ("数值格式化（小数位 / 百分比 / 科学计数法）", self.action_number_format),
            ("日期标准化", self.action_date_format),
            ("字符串处理（大小写 / 空格 / 特殊字符）", self.action_string_process),
            ("查看当前格式化规则", self.action_show_rule),
        ])

    def action_transform(self):
        df = self.require_data()
        mode = ask_choice("请选择转换模式：", ["行转列（按键字段聚合）", "列转行（逐行模式）"])
        delimiter = ask_text("请输入分隔符（直接回车默认为逗号）：", allow_empty=True) or ","
        connector = ask_text("请输入连接符（标签与值之间，直接回车默认为冒号）：", allow_empty=True) or ":"
        prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True)
        suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True)
        if mode.startswith("行转列"):
            key = ask_column(df.columns, "请选择聚合键字段：")
            value = ask_column([c for c in df.columns if c != key], "请选择值字段：")
            result = transform.row_to_column(df, key, value, delimiter, connector, prefix, suffix)
            name = "行转列结果"
        else:
            cols = ask_columns(df.columns, "请选择参与转换的字段")
            mark_label = ask_choice("请选择文本标记方式：", ["单引号 '", '双引号 "', "无标记"])
            mark = {"单引号 '": "single", '双引号 "': "double", "无标记": "none"}[mark_label]
            result = transform.column_to_row(df, cols, delimiter, connector, prefix, suffix, mark)
            name = "列转行结果"
        new_name = self.add_dataset(name, result)
        print_info(f"转换完成，已生成新数据集：{new_name}")
        print_df(result)
        self.session.log(f"{mode}转换", "")

    def action_mapping(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择要替换的字段：")
        path = ask_existing_file("请输入映射表路径（xlsx/csv，第一列为原值，第二列为新值）：")
        mapping = formatting.load_mapping_table(path)
        new_df = formatting.replace_enumerated(df, col, mapping)
        changed = int((new_df[col].astype(str) != df[col].astype(str)).sum())
        self.set_data(new_df, "枚举值替换")
        self.rule.mapping_path = path
        print_info(f"枚举值替换完成，共替换 {changed} 处。")

    def action_number_format(self):
        df = self.require_data()
        cols = ask_columns(df.columns, "请选择要格式化的字段")
        label = ask_choice("请选择数值格式：", ["保留指定小数位", "百分比", "科学计数法"])
        mode = {"保留指定小数位": "decimal", "百分比": "percent", "科学计数法": "scientific"}[label]
        decimals = ask_int("请输入小数位数（0-10，默认 2）：", 0, 10, default=2)
        new_df = df.copy()
        for col in cols:
            new_df[col] = formatting.format_numeric(new_df, col, mode, decimals).values
        self.set_data(new_df, "数值格式化")
        self.rule.number_format = mode
        self.rule.decimal_places = decimals

    def action_date_format(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择日期字段：")
        options = {
            "YYYY-MM-DD": "%Y-%m-%d",
            "YYYY/MM/DD": "%Y/%m/%d",
            "YYYY年MM月DD日": "%Y年%m月%d日",
            "YYYYMMDD": "%Y%m%d",
        }
        label = ask_choice("请选择目标日期格式：", list(options) + ["自定义格式"])
        if label == "自定义格式":
            fmt = ask_text("请输入 strftime 格式（如 %Y-%m-%d）：")
        else:
            fmt = options[label]
        new_df = formatting.standardize_dates(df, col, fmt)
        self.set_data(new_df, "日期标准化")
        self.rule.date_format = fmt

    def action_string_process(self):
        df = self.require_data()
        text_cols = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
        if not text_cols:
            raise ValueError("当前数据没有可处理的文本字段。")
        cols = ask_columns(text_cols, "请选择要处理的文本字段")
        options = {
            "转大写": "upper",
            "转小写": "lower",
            "首字母大写": "title",
            "去除首尾空格": "trim",
            "去除所有空格": "remove_spaces",
            "过滤特殊字符": "filter_special",
        }
        label = ask_choice("请选择字符串处理方式：", list(options))
        mode = options[label]
        new_df = df.copy()
        for col in cols:
            new_df = formatting.process_strings(new_df, col, mode)
        self.set_data(new_df, "字符串处理")
        self.rule.string_processing_mode = mode

    def action_show_rule(self):
        print_title("当前格式化规则")
        for key, value in asdict(self.rule).items():
            print(f"  {key}: {value if value is not None else '未设置'}")

    # ================================================================== 3. 数据内容清洗
    def menu_clean(self):
        self.run_submenu("数据内容清洗", [
            ("缺失值统计（字段 / 记录维度）", self.action_missing_stats),
            ("缺失值处理（删除或填充）", self.action_missing_handle),
            ("IQR 异常值检测", self.action_outlier_detect),
            ("异常值处理（标记 / 替换）", self.action_outlier_handle),
            ("Z-score 标准化", self.action_zscore),
        ])

    def action_missing_stats(self):
        df = self.require_data()
        field_stats, record_stats = data_processor.missing_statistics(df)
        print_title("按字段统计缺失值")
        print_df(field_stats, max_rows=500)
        print_title("按记录统计缺失值")
        print_df(record_stats, max_rows=500)
        total_cells = df.shape[0] * df.shape[1]
        missing_cells = int(df.isna().sum().sum())
        rows_with_missing = int(df.isna().any(axis=1).sum())
        rate = missing_cells / total_cells if total_cells else 0.0
        print_info(f"总体缺失比例：{rate:.2%}；含缺失值的记录数：{rows_with_missing}")
        self.session.log("缺失值统计")

    def action_missing_handle(self):
        df = self.require_data()
        strategy = ask_choice("请选择缺失值处理方式：", ["删除含缺失值的记录", "按字段填充缺失值"])
        if strategy.startswith("删除"):
            cols = ask_columns(df.columns, "请选择判断缺失的字段（全部字段选 all）")
            new_df = data_processor.delete_missing_rows(df, cols)
            removed = len(df) - len(new_df)
            self.set_data(new_df, "删除缺失值记录")
            print_info(f"已删除 {removed} 条记录。")
            return
        cols = ask_columns(df.columns, "请选择要填充的字段")
        methods = {
            "均值": "mean",
            "中位数": "median",
            "众数": "mode",
            "前值填充": "ffill",
            "后值填充": "bfill",
            "0 填充": "zero",
            "自定义常量": "constant",
        }
        label = ask_choice("请选择填充方法：", list(methods))
        method = methods[label]
        value = ask_text("请输入常量值：") if method == "constant" else None
        new_df = df.copy()
        for col in cols:
            if method == "constant":
                const = value
                if pd.api.types.is_numeric_dtype(new_df[col]):
                    try:
                        const = float(value)
                    except ValueError:
                        raise ValueError(f"字段 {col} 为数值型，常量值必须为数字。")
                new_df = data_processor.fill_constant(new_df, col, const)
            else:
                new_df = data_processor.handle_missing_values_fill(new_df, col, method)
        self.set_data(new_df, "缺失值填充")
        print_info("缺失值填充完成。")

    def action_outlier_detect(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择要检测异常值的数值字段：")
        lower, upper = analysis.iqr_bounds(df, col)
        outliers = analysis.detect_outliers_iqr(df, col)
        print_info(f"IQR 边界：下界 {lower:.4f}，上界 {upper:.4f}")
        print_info(f"检测到异常值记录 {len(outliers)} 条：")
        print_df(outliers)
        self.session.log("IQR异常值检测")

    def action_outlier_handle(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择要处理异常值的数值字段：")
        label = ask_choice("请选择异常值处理方式：", ["标记异常值（新增标记列）", "截断至 IQR 边界", "替换为中位数", "替换为缺失值"])
        mode = {
            "标记异常值（新增标记列）": "mark",
            "截断至 IQR 边界": "clip",
            "替换为中位数": "median",
            "替换为缺失值": "missing",
        }[label]
        outlier_count = len(analysis.detect_outliers_iqr(df, col))
        new_df = data_processor.handle_outliers(df, col, mode)
        self.set_data(new_df, "异常值处理")
        print_info(f"异常值处理完成，共识别异常值 {outlier_count} 条。")

    def action_zscore(self):
        df = self.require_data()
        cols = ask_columns(df.columns, "请选择要进行 Z-score 标准化的数值字段")
        new_df = df.copy()
        for col in cols:
            new_df = data_processor.zscore_normalize(new_df, col)
        self.set_data(new_df, "Z-score标准化")
        print_info("Z-score 标准化完成，已新增 *_zscore 字段。")

    # ================================================================== 4. 统计分析
    def menu_stats(self):
        self.run_submenu("统计分析", [
            ("描述性统计", self.action_descriptive),
            ("数据分布分析（频数分布表）", self.action_distribution),
            ("相关系数（Pearson / Spearman）", self.action_correlation),
        ])

    def action_descriptive(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择要统计的字段：")
        stats = analysis.get_descriptive_stats(df, col)
        print_title(f"描述性统计：{col}")
        if "mean" in stats:
            print(f"  均值（mean）：{stats['mean']:.4f}")
            print(f"  中位数（median）：{stats['median']:.4f}")
            print(f"  标准差（std）：{stats['std']:.4f}")
            print(f"  极差（range）：{stats['range']:.4f}")
            print(f"  25% 分位数：{stats['quartiles']['25%']:.4f}")
            print(f"  75% 分位数：{stats['quartiles']['75%']:.4f}")
        else:
            print(f"  众数（mode）：{stats['mode']}")
            print(f"  唯一值数量（unique_count）：{stats['unique_count']}")
            table = pd.DataFrame({
                "取值": list(stats["counts"].keys()),
                "频数": list(stats["counts"].values()),
                "频率": [round(stats["frequencies"][k], 4) for k in stats["counts"]],
            })
            print_df(table, max_rows=200)
        self.session.log(f"描述性统计：{col}")

    def action_distribution(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择数值字段：")
        label = ask_choice("请选择分箱方式：", ["等宽分箱", "等频分箱"])
        method = "width" if label == "等宽分箱" else "frequency"
        bins = ask_int("请输入分箱数（2-100，默认 10）：", 2, 100, default=10)
        table = analysis.frequency_distribution(df, col, method, bins)
        print_title(f"频数分布表：{col}（{label}，{bins} 组）")
        print_df(table, max_rows=200)
        if ask_yes_no("是否将该分布表保存到历史结果？", default=False):
            path = self.session.save_result(table, f"频数分布_{col}")
            print_info(f"已保存：{path}")
        else:
            self.session.log(f"频数分布：{col}")

    def action_correlation(self):
        df = self.require_data()
        cols = ask_columns(df.columns, "请选择至少两个数值字段")
        if len(cols) < 2:
            raise ValueError("请至少选择两个数值字段。")
        label = ask_choice("请选择相关系数方法：", ["Pearson", "Spearman"])
        matrix = analysis.correlation_matrix(df, cols, label.lower())
        print_title(f"{label} 相关系数矩阵")
        print_df(matrix.reset_index().rename(columns={"index": "字段"}), max_rows=200)
        if ask_yes_no("是否将相关系数矩阵保存到历史结果？", default=False):
            path = self.session.save_result(matrix.reset_index().rename(columns={"index": "字段"}), f"相关系数_{label}")
            print_info(f"已保存：{path}")
        else:
            self.session.log(f"相关系数：{label}")

    # ================================================================== 5. 数据拆分与导出
    def menu_export(self):
        self.run_submenu("数据拆分与导出", [
            ("按分类字段拆分并导出为独立 Excel 文件", self.action_split_export),
            ("导出当前数据为 Excel 文件", self.action_export_current),
        ])

    def action_split_export(self):
        df = self.require_data()
        col = ask_column(df.columns, "请选择拆分字段：")
        default_dir = os.path.join(self.session.base_dir, "exports")
        out_dir = ask_text(f"请输入输出目录（直接回车默认为 {default_dir}）：", allow_empty=True) or default_dir
        apply_rule = ask_yes_no("是否应用当前格式化规则？", default=False)
        rule = self.rule if apply_rule else None
        files = export.split_and_export(df, col, out_dir, rule)
        print_info(f"共导出 {len(files)} 个文件：")
        for item in files:
            print(f"  {item.file_path}（已应用格式化：{'是' if item.applied_formatting else '否'}）")
        self.session.log("拆分导出", out_dir)

    def action_export_current(self):
        df = self.require_data()
        path = ask_text("请输入导出文件路径（如 outputs/result.xlsx）：")
        apply_rule = ask_yes_no("是否应用当前格式化规则？", default=False)
        rule = self.rule if apply_rule else None
        item = export.export_dataframe(df, path, rule)
        print_info(f"导出完成：{item.file_path}（已应用格式化：{'是' if item.applied_formatting else '否'}）")
        self.session.log("导出数据", item.file_path)

    # ================================================================== 6. 历史记录
    def menu_history(self):
        self.run_submenu("历史记录", [
            ("查看操作历史", self.action_show_history),
            ("保存当前数据为历史结果", self.action_save_result),
            ("加载历史结果文件", self.action_load_result),
            ("导出操作历史（JSON）", self.action_export_history),
            ("加载历史记录文件（JSON）", self.action_load_history),
        ])

    def action_show_history(self):
        if not self.session.records:
            print_info("暂无操作历史记录。")
            return
        print_title("操作历史")
        print_df(self.session.records_table(), max_rows=500)

    def action_save_result(self):
        df = self.require_data()
        path = self.session.save_result(df, f"保存结果_{self.active}")
        print_info(f"结果已保存：{path}")

    def action_load_result(self):
        files = self.session.list_result_files()
        if not files:
            raise ValueError("暂无可加载的历史结果文件。")
        names = [os.path.basename(f) for f in files]
        chosen = ask_choice("请选择要加载的结果文件：", names)
        path = files[names.index(chosen)]
        df = self.session.load_result(path)
        base = os.path.splitext(chosen)[0]
        name = self.add_dataset(f"历史_{base}", df)
        self.session.log("加载历史结果", path)
        print_info(f"已加载为数据集：{name}（{len(df)} 行 × {df.shape[1]} 列）")

    def action_export_history(self):
        raw = ask_text("请输入保存路径（直接回车使用默认路径）：", allow_empty=True)
        path = self.session.save_history(raw or None)
        print_info(f"操作历史已导出至：{path}")

    def action_load_history(self):
        path = ask_existing_file("请输入历史记录 JSON 文件路径：")
        count = self.session.load_history(path)
        print_info(f"已加载 {count} 条历史记录。")


def main():
    app = App()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n程序已中断退出。")


if __name__ == "__main__":
    main()
