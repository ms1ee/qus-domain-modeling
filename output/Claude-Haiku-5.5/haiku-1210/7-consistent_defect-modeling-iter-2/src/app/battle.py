"""Battle setup, continuation, and history viewing."""
from app.ui import format_time, read_choice, read_text
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame

GAME_CHOICES = {
    "1": ("gomoku", GomokuGame, "五子棋 (Gomoku)"),
    "2": ("xiangqi", XiangqiGame, "中国象棋 (Chinese Chess)"),
}


def _pick_game_type(console):
    console.print("\n请选择游戏类型：")
    for key, (_, _, label) in GAME_CHOICES.items():
        console.print(f"  {key}. {label}")
    choice = read_choice(console, "请输入编号 (1-2): ", ["1", "2"])
    return GAME_CHOICES[choice]


def _pick_player(pm, console, label, exclude_id=None):
    while True:
        players = pm.list_players()
        console.print(f"\n{label}：请选择玩家")
        if not players:
            console.print("  （暂无玩家档案）")
        for p in players:
            console.print(f"  ID {p.player_id}: {p.name}")
        raw = read_text(console, "输入玩家 ID 选择，或输入 n 新建玩家: ")
        if raw.lower() == "n":
            name = read_text(console, "请输入新玩家名称: ")
            player = pm.create_player(name)
            if player is None:
                console.print("创建失败：名称为空或已存在。")
                continue
            console.print(f"已创建玩家 {player.name} (ID {player.player_id})")
            if exclude_id is not None and player.player_id == exclude_id:
                continue
            return player
        if raw.isdigit():
            player = pm.get_player(int(raw))
            if player is None:
                console.print("该 ID 不存在，请重新输入。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                console.print("对手不能与自己相同，请重新选择。")
                continue
            return player
        console.print("输入无效，请输入玩家 ID 或 n。")


def start_new_battle(db, pm, config, console):
    _, game_cls, label = _pick_game_type(console)
    console.print(f"\n已选择：{label}")
    p1 = _pick_player(pm, console, "玩家一（先手/黑方或红方）")
    p2 = _pick_player(pm, console, "玩家二", exclude_id=p1.player_id)
    game = game_cls(p1, p2, db, config)
    return game.run(input_func=console.input, output=console.print)


def continue_battle(db, pm, config, console):
    rows = db.get_unfinished_games()
    if not rows:
        console.print("没有未完成的对局。")
        return None
    console.print("\n未完成的对局：")
    for i, row in enumerate(rows, 1):
        name = "五子棋" if row["game_type"] == "gomoku" else "中国象棋"
        console.print(f"  {i}. [{name}] {row['player1_name']} vs {row['player2_name']} "
                      f"| 已走 {row['total_moves']} 步 | 开始于 {format_time(row['start_time'])}")
    choice = read_choice(console, "请选择要继续的对局编号（输入对应数字）: ",
                         [str(i) for i in range(1, len(rows) + 1)])
    row = rows[int(choice) - 1]
    game_cls = XiangqiGame if row["game_type"] == "xiangqi" else GomokuGame
    p1 = pm.get_player(row["player1_id"])
    p2 = pm.get_player(row["player2_id"])
    if p1 is None or p2 is None:
        console.print("对局玩家档案已被删除，无法继续。")
        return None
    game = game_cls(p1, p2, db, config)
    game.game_id = row["id"]
    game.start_time = row["start_time"]
    try:
        game.replay(row["move_sequence"].split())
    except ValueError as exc:
        console.print(f"恢复对局失败：{exc}")
        return None
    console.print(f"已恢复对局，共 {len(game.history)} 步。")
    return game.run(input_func=console.input, output=console.print)


def view_history(db, console):
    rows = db.list_games()
    if not rows:
        console.print("暂无历史对局记录。")
        return
    console.print("\n{:<5}{:<10}{:<18}{:<18}{:<20}{:<20}{:<7}{:<10}{:<10}".format(
        "ID", "类型", "玩家一", "玩家二", "开始时间", "结束时间", "步数", "胜者", "状态"))
    for r in rows:
        game_name = "五子棋" if r["game_type"] == "gomoku" else "象棋"
        console.print("{:<5}{:<10}{:<18}{:<18}{:<20}{:<20}{:<7}{:<10}{:<10}".format(
            r["id"], game_name, str(r["player1_name"]), str(r["player2_name"]),
            format_time(r["start_time"]), format_time(r["end_time"]),
            r["total_moves"], str(r["winner_name"] or "-"), r["status"]))
    raw = read_text(console, "输入对局 ID 查看完整走法（直接回车返回）: ")
    if raw.isdigit():
        row = db.get_game(int(raw))
        if row is None:
            console.print("未找到该对局。")
            return
        console.print(f"对局 {row['id']} 完整走法：{row['move_sequence'] or '（无）'}")
