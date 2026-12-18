"""Interactive command-line interface: menus and operation handlers."""
import os

import pandas as pd

import analysis
import data_loader
import data_processor
import exporter
import formatter
import transformer
from menu import CommandMenu, MenuItem
from state import Dataset, Session
from utils import (
    NavigateTo,
    ask_choice,
    ask_column,
    ask_int,
    ask_multi_choice,
    ask_text,
    ask_yes_no,
    print_error,
)

DEFAULT_OUTPUT_DIR = "output_split"
DELIMITER_OPTIONS = [("逗号 ,", ","), ("分号 ;", ";"), ("竖线 |", "|"), ("空格", " "),
                     ("换行符", "\n"), ("顿号 、", "、")]
TEXT_MARK_OPTIONS = [("单引号 '", "single"), ('双引号 "', "double"), ("不标记", "none")]
NUMBER_MODE_OPTIONS = [("保留小数位数", "decimal"), ("百分比", "percent"), ("科学计数法", "scientific")]
DATE_FORMAT_OPTIONS = [("YYYY-MM-DD", "%Y-%m-%d"), ("YYYY/MM/DD", "%Y/%m/%d"),
                       ("YYYY年MM月DD日", "%Y年%m月%d日"), ("YYYYMMDD", "%Y%m%d"), ("自定义格式", None)]
STRING_MODE_OPTIONS = [("转大写", "upper"), ("转小写", "lower"), ("首字母大写", "title"),
                       ("去除所有空格", "strip_spaces"), ("过滤特殊字符", "filter_special")]
FILL_METHOD_OPTIONS = [("均值填充", "mean"), ("中位数填充", "median"), ("众数填充", "mode"),
                       ("填充为0", "zero"), ("前向填充", "ffill"), ("后向填充", "bfill")]
OUTLIER_MODE_OPTIONS = [("标记异常值（新增异常标记列）", "mark"), ("替换为IQR边界值", "clip"),
                        ("替换为空值", "nan"), ("删除异常记录", "delete")]
BINNING_OPTIONS = [("等宽分箱", "equal_width"), ("等频分箱", "equal_frequency")]
CORRELATION_OPTIONS = [("Pearson（皮尔逊）", "pearson"), ("Spearman（斯皮尔曼）", "spearman")]


# ----- generic helpers ------------------------------------------------
def _labels(options):
    return [label for label, _ in options]


def _choose(prompt, options):
    idx = ask_choice(prompt, _labels(options))
    return options[idx][1]


def _require_dataset(session: Session) -> Dataset:
    if session.current is None:
        raise ValueError("当前没有已导入的数据，请先执行【数据导入】。")
    return session.current


def _is_numeric_field(df, column) -> bool:
    try:
        data_processor.numeric_values(df, column)
        return True
    except ValueError:
        return False


def _pick_column(df, prompt, numeric=False, categorical=False):
    columns = list(df.columns)
    if numeric:
        columns = [c for c in columns if _is_numeric_field(df, c)]
    if categorical:
        columns = [c for c in columns if not _is_numeric_field(df, c)]
    if not columns:
        raise ValueError("没有符合条件的字段。")
    return ask_column(prompt, columns)


def _emit(session: Session, title: str, text: str) -> None:
    """Print a result, remember it as the latest result and offer saving."""
    print(text)
    session.last_result = (title, text)
    if ask_yes_no("是否将本次结果保存到文件？", default=False):
        saved = session.save_result(title, text)
        print(f"结果已保存：{saved.file_path}")


def _store_as_dataset(session: Session, df, base_name, operation, parameters) -> None:
    dataset = session.add_dataset(base_name, df)
    session.set_current(dataset.name)
    session.record(operation, parameters)
    print(f"已生成数据集：{dataset.name}（{len(df)} 行 × {len(df.columns)} 列）")
    print(df.head(session.preview_rows).to_string())


def _update_current(session: Session, df, operation, parameters) -> None:
    session.set_current_df(df)
    session.record(operation, parameters)
    print(f"当前数据集已更新：{len(df)} 行 × {len(df.columns)} 列")


def _format_stats(stats: dict) -> str:
    if "mean" in stats:
        quartiles = stats["quartiles"]
        return "\n".join([
            f"均值：{stats['mean']:.4f}",
            f"中位数：{stats['median']:.4f}",
            f"标准差：{stats['std']:.4f}",
            f"极差：{stats['range']:.4f}",
            f"25%分位数（Q1）：{quartiles['25%']:.4f}",
            f"75%分位数（Q3）：{quartiles['75%']:.4f}",
        ])
    lines = [f"众数：{stats['mode']}", f"唯一值数量：{stats['unique_count']}", "取值\t频数\t频率"]
    for key, count in stats["counts"].items():
        lines.append(f"{key}\t{count}\t{stats['frequencies'][key]:.2%}")
    return "\n".join(lines)


# ----- 2.1 data import ------------------------------------------------
def import_file(session: Session) -> None:
    path = ask_text("请输入Excel文件路径（.xlsx / .xls）：", allow_nav=False)
    path = path.strip().strip('"').strip("'")
    workbook = data_loader.open_workbook(path)
    print(f"文件：{workbook.file_name}  格式：{workbook.format}  工作表数量：{workbook.sheet_count}")
    print("工作表列表：")
    for idx, name in enumerate(workbook.sheet_names, 1):
        print(f"  {idx}. {name}")

    mode = ask_choice("请选择导入方式", ["导入单个工作表", "导入多个工作表", "批量导入全部工作表"])
    if mode == 0:
        names = [workbook.sheet_names[ask_choice("请选择工作表", workbook.sheet_names)]]
    elif mode == 1:
        indices = ask_multi_choice("请输入工作表编号", workbook.sheet_names)
        names = [workbook.sheet_names[i] for i in indices]
    else:
        names = list(workbook.sheet_names)

    frames = data_loader.read_sheets(workbook.file_path, names)
    last_name = None
    for name in names:
        df = frames[name]
        worksheet = data_loader.make_worksheet(name, df)
        dataset = session.add_dataset(f"{workbook.file_name}[{name}]", df, source_sheet=name)
        last_name = dataset.name
        print(f"  已导入工作表「{worksheet.name}」：{worksheet.row_count} 行 × {worksheet.column_count} 列")
    session.set_current(last_name)
    session.record("数据导入", f"file={workbook.file_path};sheets={names}")
    print(f"导入完成，当前数据集：{last_name}")
    show_metadata(session)


def show_metadata(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    fields = data_loader.build_metadata(df)
    print(f"数据集：{dataset.name}  行数：{len(df)}  列数：{len(df.columns)}")
    table = pd.DataFrame([
        {"字段名": f.name, "数据类型": f.data_type, "缺失率": f"{f.missing_rate:.2%}"}
        for f in fields
    ])
    print(table.to_string(index=False))


def preview_data(session: Session) -> None:
    dataset = _require_dataset(session)
    rows = ask_int("请输入预览行数", default=session.preview_rows, min_value=1, max_value=10000)
    session.preview_rows = rows
    print(dataset.df.head(rows).to_string())


def switch_dataset(session: Session) -> None:
    if not session.datasets:
        raise ValueError("当前没有已导入的数据集。")
    names = list(session.datasets.keys())
    idx = ask_choice("请选择当前数据集", names)
    session.set_current(names[idx])
    print(f"当前数据集已切换为：{names[idx]}")


# ----- 2.2 data format operations ------------------------------------
def transform_config() -> transformer.TransformationConfig:
    labels = _labels(DELIMITER_OPTIONS) + ["自定义分隔符"]
    idx = ask_choice("请选择分隔符", labels)
    if idx < len(DELIMITER_OPTIONS):
        delimiter = DELIMITER_OPTIONS[idx][1]
    else:
        delimiter = ask_text("请输入自定义分隔符：", allow_nav=False)
    connector = ask_text("请输入连接符（可留空）：", allow_empty=True, allow_nav=False)
    prefix = ask_text("请输入前缀文本（可留空）：", allow_empty=True, allow_nav=False)
    suffix = ask_text("请输入后缀文本（可留空）：", allow_empty=True, allow_nav=False)
    mark = _choose("请选择文本标记方式", TEXT_MARK_OPTIONS)
    return transformer.TransformationConfig(
        delimiter=delimiter,
        connector=connector,
        prefix=prefix,
        suffix=suffix,
        text_marking_mode=mark,
    )


def transform_row_to_column(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    key = _pick_column(df, "请选择聚合关键字段")
    value = _pick_column(df, "请选择值字段")
    config = transform_config()
    result = transformer.row_to_column(df, key, value, config)
    _store_as_dataset(session, result, f"{dataset.name}_行转列", "行列转换-行转列",
                      f"key={key};value={value};delimiter={config.delimiter!r};connector={config.connector!r}")


def transform_column_to_row(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    id_column = _pick_column(df, "请选择保留的记录标识字段")
    others = [c for c in df.columns if c != id_column]
    if not others:
        raise ValueError("没有可转换的字段。")
    indices = ask_multi_choice("请选择需要转为行的字段", [str(c) for c in others])
    value_columns = [others[i] for i in indices]
    config = transform_config()
    result = transformer.column_to_row(df, id_column, value_columns, config)
    _store_as_dataset(session, result, f"{dataset.name}_列转行", "行列转换-列转行",
                      f"id={id_column};columns={[str(c) for c in value_columns]}")


def transform_row_text(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    indices = ask_multi_choice("请选择参与逐行转换的字段", [str(c) for c in df.columns])
    columns = [df.columns[i] for i in indices]
    config = transform_config()
    result = transformer.row_by_row_text(df, columns, config)
    _store_as_dataset(session, result, f"{dataset.name}_逐行文本", "行列转换-逐行文本",
                      f"columns={[str(c) for c in columns]};text_mark={config.text_marking_mode}")


def _add_rule(session: Session, rule: formatter.FormattingRule) -> None:
    formatter.validate_rule(rule)
    session.formatting_rules.append(rule)
    session.record("数据格式化规则配置", rule.describe())
    print(f"已添加规则：{rule.describe()}（导出时可选择应用）")


def add_enum_rule(session: Session) -> None:
    dataset = _require_dataset(session)
    path = ask_text("请输入映射表路径（.csv/.xlsx，无表头，前两列为 原值、新值）：", allow_nav=False)
    path = path.strip().strip('"').strip("'")
    mapping = formatter.load_mapping_table(path)
    column = _pick_column(dataset.df, "请选择需要替换枚举值的字段", categorical=True)
    _add_rule(session, formatter.FormattingRule(rule_type="enum", column=column,
                                                mapping=mapping, mapping_path=path))


def add_number_rule(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择数值字段", numeric=True)
    mode = _choose("请选择数值格式", NUMBER_MODE_OPTIONS)
    places = ask_int("请输入小数位数", default=2, min_value=0, max_value=10)
    _add_rule(session, formatter.FormattingRule(rule_type="number", column=column,
                                                decimal_places=places, number_mode=mode))


def add_date_rule(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择日期字段")
    fmt = _choose("请选择日期格式", DATE_FORMAT_OPTIONS)
    if fmt is None:
        fmt = ask_text("请输入日期格式（如 %Y-%m-%d）：", allow_nav=False)
    _add_rule(session, formatter.FormattingRule(rule_type="date", column=column, date_format=fmt))


def add_string_rule(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择字符串字段")
    mode = _choose("请选择字符串处理方式", STRING_MODE_OPTIONS)
    _add_rule(session, formatter.FormattingRule(rule_type="string", column=column, string_mode=mode))


def manage_rules(session: Session) -> None:
    if not session.formatting_rules:
        print("当前没有已配置的格式化规则。")
        return
    for idx, rule in enumerate(session.formatting_rules, 1):
        print(f"  {idx}. {rule.describe()}")
    if ask_yes_no("是否清空所有格式化规则？", default=False):
        session.formatting_rules.clear()
        print("已清空所有格式化规则。")


def preview_rules(session: Session) -> None:
    dataset = _require_dataset(session)
    if not session.formatting_rules:
        raise ValueError("尚未配置任何格式化规则。")
    result = formatter.apply_formatting(dataset.df, session.formatting_rules)
    _emit(session, "格式化规则预览", result.head(session.preview_rows).to_string())


# ----- 2.3 cleaning ---------------------------------------------------
def missing_statistics(session: Session) -> None:
    dataset = _require_dataset(session)
    stats = data_processor.missing_statistics(dataset.df)
    text = (
        "【按字段统计】\n" + stats["by_field"].to_string(index=False)
        + f"\n\n存在缺失值的记录数：{stats['records_with_missing']} / {len(dataset.df)}"
        + "\n\n【按记录统计（前20条）】\n" + stats["by_record"].head(20).to_string(index=False)
    )
    _emit(session, "缺失值统计", text)


def missing_handling(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    action = ask_choice("请选择缺失值处理方式", ["删除含缺失值的记录", "填充指定字段的缺失值"])
    if action == 0:
        scope = ask_choice("请选择删除范围", ["所有字段", "指定字段"])
        columns = None
        if scope == 1:
            columns = [_pick_column(df, "请选择字段")]
        new_df = data_processor.drop_missing_records(df, columns)
        _update_current(session, new_df, "缺失值处理-删除",
                        f"columns={columns};removed={len(df) - len(new_df)}")
    else:
        column = _pick_column(df, "请选择需要填充的字段")
        method = _choose("请选择填充方式", FILL_METHOD_OPTIONS)
        if not df[column].isna().any():
            print("该字段不存在缺失值，无需填充。")
            return
        new_df = data_processor.handle_missing_values_fill(df, column, method)
        _update_current(session, new_df, "缺失值处理-填充", f"column={column};method={method}")


def outlier_detection(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    column = _pick_column(df, "请选择数值字段", numeric=True)
    lower, upper = analysis.iqr_bounds(df, column)
    outliers = analysis.detect_outliers_iqr(df, column)
    text = (
        f"字段：{column}\nIQR下界：{lower:.4f}  IQR上界：{upper:.4f}\n"
        f"异常值数量：{len(outliers)}（占比 {len(outliers) / len(df):.2%}）\n"
        + (outliers.head(50).to_string() if len(outliers) else "未检测到异常值。")
    )
    session.record("异常值检测", f"column={column}")
    _emit(session, f"异常值检测-{column}", text)


def outlier_handling(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    column = _pick_column(df, "请选择数值字段", numeric=True)
    lower, upper = analysis.iqr_bounds(df, column)
    mode = _choose("请选择异常值处理方式", OUTLIER_MODE_OPTIONS)
    new_df = data_processor.handle_outliers(df, column, mode, lower, upper)
    _update_current(session, new_df, "异常值处理", f"column={column};mode={mode}")


def zscore_handling(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择数值字段", numeric=True)
    new_df, params = analysis.zscore_normalize(dataset.df, column)
    _update_current(session, new_df, "Z-score标准化", f"column={column}")
    print(f"均值：{params['mean']:.4f}  标准差：{params['std']:.4f}  新增列：{column}_zscore")


# ----- 2.4 statistics -------------------------------------------------
def descriptive_statistics(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择需要统计的字段")
    stats = analysis.get_descriptive_stats(dataset.df, column)
    session.record("描述性统计", f"column={column}")
    _emit(session, f"描述性统计-{column}", f"字段：{column}\n" + _format_stats(stats))


def frequency_distribution(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择数值字段", numeric=True)
    method = _choose("请选择分箱方式", BINNING_OPTIONS)
    bins = ask_int("请输入分箱数量", default=10, min_value=2, max_value=100)
    table = analysis.frequency_distribution(dataset.df, column, method, bins)
    session.record("频数分布", f"column={column};method={method};bins={bins}")
    _emit(session, f"频数分布-{column}", table.to_string(index=False))


def correlation_analysis(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    numeric_columns = [c for c in df.columns if _is_numeric_field(df, c)]
    if len(numeric_columns) < 2:
        raise ValueError("数值字段少于两个，无法进行相关性分析。")
    indices = ask_multi_choice("请选择至少两个数值字段", [str(c) for c in numeric_columns])
    if len(indices) < 2:
        raise ValueError("请至少选择两个数值字段。")
    columns = [numeric_columns[i] for i in indices]
    method = _choose("请选择相关系数方法", CORRELATION_OPTIONS)
    matrix = analysis.correlation_matrix(df, columns, method)
    session.record("相关性分析", f"columns={[str(c) for c in columns]};method={method}")
    _emit(session, f"相关性分析-{method}", matrix.round(4).to_string())


# ----- 2.5 split & export ---------------------------------------------
def split_preview(session: Session) -> None:
    dataset = _require_dataset(session)
    column = _pick_column(dataset.df, "请选择拆分字段", categorical=True)
    groups = exporter.split_dataset(dataset.df, column)
    rows = []
    used = set()
    for label, sub in groups.items():
        rows.append({"分类取值": label, "工作表名": exporter.make_sheet_name(label, used), "记录数": len(sub)})
    print(pd.DataFrame(rows).to_string(index=False))


def split_export(session: Session) -> None:
    dataset = _require_dataset(session)
    df = dataset.df
    column = _pick_column(df, "请选择拆分依据的分类字段", categorical=True)
    apply_rules = False
    if session.formatting_rules:
        apply_rules = ask_yes_no("是否应用已配置的格式化规则？", default=True)
    output_dir = ask_text(f"请输入输出目录（默认 {DEFAULT_OUTPUT_DIR}）：", allow_empty=True, allow_nav=False)
    output_dir = output_dir or DEFAULT_OUTPUT_DIR
    files = exporter.export_split(df, column, output_dir,
                                  apply_formatting=apply_rules, rules=session.formatting_rules)
    print(f"共导出 {len(files)} 个文件：")
    for item in files:
        print(f"  {item.file_path}  工作表「{item.sheet_name}」 {item.row_count} 条记录")
    session.record("数据拆分与导出",
                   f"column={column};files={len(files)};apply_formatting={apply_rules};dir={output_dir}")


# ----- history & results ----------------------------------------------
def view_history(session: Session) -> None:
    if not session.history:
        print("暂无操作历史。")
        return
    rows = [{
        "序号": idx,
        "时间": record.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        "操作类型": record.operation_type,
        "参数": record.parameters,
    } for idx, record in enumerate(session.history, 1)]
    print(pd.DataFrame(rows).to_string(index=False))


def save_last_result(session: Session) -> None:
    if session.last_result is None:
        raise ValueError("暂无可保存的结果，请先执行分析操作。")
    title, text = session.last_result
    saved = session.save_result(title, text)
    print(f"结果已保存：{saved.file_path}")


def load_saved_result(session: Session) -> None:
    files = session.list_saved_results()
    if not files:
        print("没有已保存的结果。")
        return
    idx = ask_choice("请选择要查看的已保存结果", [os.path.basename(f) for f in files])
    saved = session.load_result(files[idx])
    print(f"保存时间：{saved.saved_at:%Y-%m-%d %H:%M:%S}  文件：{saved.file_path}")
    print(saved.content)


# ----- menus ----------------------------------------------------------
def build_menus():
    transform_menu = CommandMenu("行列转换", [
        MenuItem("行转列（按聚合关键字段合并值）", transform_row_to_column),
        MenuItem("列转行（字段拆分为记录行）", transform_column_to_row),
        MenuItem("逐行文本模式（每行生成一段文本）", transform_row_text),
    ])
    format_menu = CommandMenu("数据格式操作", [
        MenuItem("行列转换", transform_menu.run),
        MenuItem("枚举值替换（映射表）", add_enum_rule),
        MenuItem("数值格式化（小数位/百分比/科学计数法）", add_number_rule),
        MenuItem("日期标准化", add_date_rule),
        MenuItem("字符串处理（大小写/空格/特殊字符）", add_string_rule),
        MenuItem("查看或清空已配置的格式化规则", manage_rules),
        MenuItem("预览应用格式化规则后的数据", preview_rules),
    ])
    cleaning_menu = CommandMenu("数据内容清洗", [
        MenuItem("缺失值统计（按字段与记录）", missing_statistics),
        MenuItem("缺失值处理（删除或填充）", missing_handling),
        MenuItem("IQR异常值检测", outlier_detection),
        MenuItem("异常值处理（标记或替换）", outlier_handling),
        MenuItem("Z-score标准化", zscore_handling),
    ])
    stats_menu = CommandMenu("统计分析", [
        MenuItem("描述性统计", descriptive_statistics),
        MenuItem("数值字段频数分布（等宽/等频）", frequency_distribution),
        MenuItem("字段相关系数（Pearson/Spearman）", correlation_analysis),
    ])
    split_menu = CommandMenu("数据拆分与导出", [
        MenuItem("查看拆分结果预览", split_preview),
        MenuItem("按分类字段拆分并导出Excel", split_export),
    ])
    import_menu = CommandMenu("数据导入", [
        MenuItem("导入Excel文件（单表/多表/批量）", import_file),
        MenuItem("查看当前数据集元数据", show_metadata),
        MenuItem("数据预览", preview_data),
        MenuItem("切换当前数据集", switch_dataset),
    ])
    history_menu = CommandMenu("操作历史与结果管理", [
        MenuItem("查看操作历史", view_history),
        MenuItem("保存最近一次结果", save_last_result),
        MenuItem("加载并查看已保存结果", load_saved_result),
    ])
    main_menu = CommandMenu("命令行数据预处理与分析工具（主菜单）", [
        MenuItem("数据导入", import_menu.run),
        MenuItem("数据格式操作", format_menu.run),
        MenuItem("数据内容清洗", cleaning_menu.run),
        MenuItem("统计分析", stats_menu.run),
        MenuItem("数据拆分与导出", split_menu.run),
        MenuItem("操作历史与结果管理", history_menu.run),
    ], zero_label="退出程序")
    return {
        "main": main_menu,
        "func1": import_menu,
        "func2": format_menu,
        "func3": cleaning_menu,
        "func4": stats_menu,
        "func5": split_menu,
        "history": history_menu,
        "results": history_menu,
    }


def run_app() -> None:
    session = Session()
    menus = build_menus()
    print("欢迎使用命令行数据预处理与分析工具。")
    target = "main"
    try:
        while True:
            try:
                menus[target].run(session)
            except NavigateTo as nav:
                if nav.target == "exit":
                    break
                target = nav.target if nav.target in menus else "main"
                continue
            if target == "main":
                break
            target = "main"
    except (EOFError, KeyboardInterrupt):
        print()
    print("感谢使用，再见！")
