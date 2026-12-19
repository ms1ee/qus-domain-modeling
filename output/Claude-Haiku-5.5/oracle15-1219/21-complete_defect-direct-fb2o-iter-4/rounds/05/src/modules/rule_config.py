"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_LABELS = {
    "equal": "统一加权（每人概率相等）",
    "score": "积分加权（概率正比于参与积分）",
    "tenure": "工龄加权（概率正比于入职月数）",
}


def _ask_positive_int(prompt):
    while True:
        text = input(prompt).strip()
        if text.isdigit() and int(text) > 0:
            return int(text)
        print("请输入正整数。")


def _ask_yes_no(prompt):
    while True:
        text = input(prompt).strip().lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def _ask_weight_rule():
    print("权重规则：")
    print("  1 - 统一加权：每位员工中奖概率相等")
    print("  2 - 积分加权：概率 = 个人积分 / 总积分")
    print("  3 - 工龄加权：概率 = 个人入职月数 / 总入职月数")
    while True:
        text = input("请选择权重规则（1/2/3）：").strip()
        if text in WEIGHT_CHOICES:
            return WEIGHT_CHOICES[text]
        print("无效选择，请输入 1、2 或 3。")


def ask_prizes():
    """Ask the user to configure up to MAX_PRIZES prizes."""
    prizes = []
    names = set()
    while len(prizes) < MAX_PRIZES:
        print(f"\n--- 配置第 {len(prizes) + 1} 个奖项（最多 {MAX_PRIZES} 个）---")
        while True:
            name = input("奖项名称：").strip()
            if not name:
                print("奖项名称不能为空。")
            elif name in names:
                print("奖项名称已存在，请重新输入。")
            else:
                break
        quantity = _ask_positive_int("奖项数量（正整数）：")
        weight_rule = _ask_weight_rule()
        allow_duplicate = _ask_yes_no("是否允许重复中奖？(y/n)：")

        prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        names.add(name)

        if len(prizes) >= MAX_PRIZES:
            print("已达到最大奖项数量。")
            break
        if not _ask_yes_no("是否继续添加奖项？(y/n)："):
            break
    return prizes


def has_duplicate_risk(prizes):
    """Repeated winners are possible when a prize allowing duplicates is followed by another prize."""
    return any(prize["allow_duplicate"] for prize in prizes[:-1])


def print_rule_summary(prizes):
    print("\n========== 抽奖规则摘要 ==========")
    for index, prize in enumerate(prizes, start=1):
        print(
            f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
            f"权重：{WEIGHT_LABELS[prize['weight_rule']]} | "
            f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
        )
    print(f"奖项总数：{len(prizes)}")
    if has_duplicate_risk(prizes):
        print("提示：存在重复中奖风险——允许重复中奖的奖项中奖者可能在后续奖项中再次中奖。")
    else:
        print("重复中奖风险：无。")
    print("==================================")


def adjust_order(prizes):
    """Let the user swap prize positions until they finish."""
    while True:
        text = input("请输入要交换的两个奖项序号（如 1 2），直接回车完成调整：").strip()
        if not text:
            break
        parts = text.split()
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            print("输入格式错误，请输入两个序号。")
            continue
        i, j = int(parts[0]), int(parts[1])
        if not (1 <= i <= len(prizes) and 1 <= j <= len(prizes)):
            print("序号超出范围。")
            continue
        prizes[i - 1], prizes[j - 1] = prizes[j - 1], prizes[i - 1]
        print_rule_summary(prizes)
    return prizes


def configure_rules():
    """Configure prizes, allow order adjustment, and ask for confirmation.

    Returns the list of prize dicts once confirmed, otherwise None.
    """
    prizes = ask_prizes()
    if not prizes:
        return None

    print_rule_summary(prizes)
    if _ask_yes_no("是否调整奖项顺序？(y/n)："):
        adjust_order(prizes)
        print_rule_summary(prizes)

    if not _ask_yes_no("确认以上规则并开始抽奖？(y/n)："):
        return None
    return prizes
