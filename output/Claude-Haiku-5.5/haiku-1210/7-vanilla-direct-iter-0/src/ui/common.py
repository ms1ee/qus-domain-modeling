"""Shared console helpers for prompts, formatting and player selection."""
import time


class ExitRequest(Exception):
    """Raised when standard input is closed or interrupted; ends the application."""


def read_input(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt) as exc:
        raise ExitRequest() from exc


def confirm(prompt):
    return read_input(prompt).lower() in ("y", "yes", "是")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


def choose_player(app, prompt, exclude_id=None):
    """Ask the user to pick a registered player. Returns Player or None."""
    while True:
        players = app.players.list_players()
        if not players:
            print("当前没有选手，请先在系统配置(S)中创建选手。")
            return None
        print("可选选手：")
        for player in players:
            print(f"  [{player.player_id}] {player.name}")
        raw = read_input(f"{prompt}（输入选手编号，0 返回）: ")
        if raw == "0":
            return None
        if not raw.isdigit():
            print("输入无效，请输入选手编号数字。")
            continue
        player = app.players.get_player(int(raw))
        if player is None:
            print("未找到该编号的选手，请重新输入。")
            continue
        if exclude_id is not None and player.player_id == exclude_id:
            print("两名选手不能相同，请重新选择。")
            continue
        return player
