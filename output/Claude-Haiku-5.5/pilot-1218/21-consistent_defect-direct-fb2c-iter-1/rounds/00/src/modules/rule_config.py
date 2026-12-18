"""Interactive lottery rule configuration."""

from utils.console import ask, ask_positive_int, ask_yes_no

MAX_PRIZES = 5

WEIGHT_RULES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (equal chance for everyone)",
    "score": "Points-based weighting (inversely proportional to participation points)",
    "tenure": "Tenure-based weighting (proportional to length of employment)",
}

WEIGHT_RULE_SHORT = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}


def configure_prizes(employee_count):
    """Walk the user through prize configuration.

    Returns a list of prize dicts when the user confirms, otherwise None.
    """
    prizes = []
    print("\n=== 抽奖规则配置 ===")
    print(f"最多可配置 {MAX_PRIZES} 个奖项。")
    while len(prizes) < MAX_PRIZES:
        prizes.append(_input_prize(prizes))
        if len(prizes) >= MAX_PRIZES:
            print("已达到奖项数量上限。")
            break
        if not ask_yes_no("是否继续添加奖项? (y/n): "):
            break

    if ask_yes_no("是否调整奖项顺序? (y/n): "):
        _adjust_order(prizes)

    _print_summary(prizes, employee_count)
    if ask_yes_no("确认以上规则并开始抽奖? (y/n): "):
        return prizes
    print("已取消抽奖。")
    return None


def _input_prize(existing_prizes):
    existing_names = {p["name"] for p in existing_prizes}
    while True:
        name = ask("奖项名称: ")
        if not name:
            print("奖项名称不能为空。")
            continue
        if name in existing_names:
            print("奖项名称已存在，请使用唯一名称。")
            continue
        break

    quantity = ask_positive_int("奖项数量（正整数）: ")

    print("加权规则：")
    print("  1. 统一加权（每位员工机会均等）")
    print("  2. 积分加权（概率与参与积分成反比）")
    print("  3. 工龄加权（概率与工龄成正比，权重 = 个人指标值 / 总指标值）")
    while True:
        choice = ask("请选择加权规则 (1/2/3): ")
        if choice in WEIGHT_RULES:
            weight_rule = WEIGHT_RULES[choice]
            break
        print("无效选项，请输入 1、2 或 3。")

    print("允许重复中奖：是否允许已在其他奖项中中奖的员工再次参与本奖项抽取。")
    allow_duplicate = ask_yes_no("是否允许重复中奖? (y/n): ")

    prize = {
        "name": name,
        "quantity": quantity,
        "weight_rule": weight_rule,
        "allow_duplicate": allow_duplicate,
    }
    print(f"已添加奖项：{name}")
    return prize


def _print_names(prizes):
    for index, prize in enumerate(prizes, start=1):
        print(f"  {index}. {prize['name']}")


def _adjust_order(prizes):
    print("输入格式：'序号 方向'，例如 '2 u' 表示第2个奖项上移，'2 d' 表示下移；直接回车结束。")
    while True:
        print("当前顺序：")
        _print_names(prizes)
        command = ask("调整指令: ")
        if not command:
            break
        parts = command.split()
        if len(parts) != 2 or not parts[0].isdigit() or parts[1].lower() not in ("u", "d"):
            print("指令格式错误。")
            continue
        index = int(parts[0]) - 1
        if not 0 <= index < len(prizes):
            print("序号超出范围。")
            continue
        target = index - 1 if parts[1].lower() == "u" else index + 1
        if not 0 <= target < len(prizes):
            print("该奖项已在边界位置，无法继续移动。")
            continue
        prizes[index], prizes[target] = prizes[target], prizes[index]


def _print_summary(prizes, employee_count):
    print("\n=== 抽奖规则摘要 ===")
    print(f"候选员工人数：{employee_count}")
    for index, prize in enumerate(prizes, start=1):
        duplicate_text = "是" if prize["allow_duplicate"] else "否"
        print(
            f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
            f"加权规则：{WEIGHT_RULE_SHORT[prize['weight_rule']]} | "
            f"允许重复中奖：{duplicate_text}"
        )
    total_quantity = sum(p["quantity"] for p in prizes)
    print(f"奖项总数：{len(prizes)}")
    print(f"奖品总数量：{total_quantity}")

    has_duplicate_option = any(p["allow_duplicate"] for p in prizes)
    if has_duplicate_option and len(prizes) > 1:
        print("[WARNING] 存在重复中奖风险：部分奖项允许重复中奖，同一员工可能在多个奖项中中奖。")
