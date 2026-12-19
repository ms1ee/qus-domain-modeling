"""Command line lobby: main menu, battle flow, configuration, history and analysis."""

import json
import os
import time
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (
    DEFAULT_DB_PATH,
    DISPLAY_STYLE_NAMES,
    DISPLAY_STYLES,
    PROJECT_ROOT,
    ConfigManager,
)

MAIN_MENU = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
ACTIVITY_WINDOW_DAYS = 7


def _format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def _display_width(text):
    return sum(2 if ord(ch) >= 0x2E80 else 1 for ch in str(text))


def _print_table(header, rows):
    widths = [_display_width(h) for h in header]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], _display_width(cell))

    def fmt(cells):
        parts = []
        for index, cell in enumerate(cells):
            text = str(cell)
            parts.append(text + " " * (widths[index] - _display_width(text)))
        return " | ".join(parts)

    print(fmt(header))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(fmt(row))


class Lobby:
    """Top-level command line controller."""

    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._running = False

    # ------------------------------------------------------------------
    # input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _read_choice(max_option, allow_zero=False):
        low = 0 if allow_zero else 1
        while True:
            raw = input("请输入选项编号: ").strip()
            if raw.isdigit() and low <= int(raw) <= max_option:
                return int(raw)
            print(f"输入无效，请输入 {low} 到 {max_option} 之间的数字。")

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run(self):
        self._running = True
        try:
            self._show_recovery_notice()
            while self._running:
                self._print_main_menu()
                choice = self._read_choice(len(MAIN_MENU))
                self._dispatch_main(choice)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，正在保存系统状态...")
        finally:
            self._shutdown()

    def _print_main_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, item in enumerate(MAIN_MENU, 1):
            print(f"{index}. {item}")

    def _dispatch_main(self, choice):
        if choice == 1:
            self.start_new_battle()
        elif choice == 2:
            self.continue_battle()
        elif choice == 3:
            self.view_history()
        elif choice == 4:
            self.analysis_center()
        elif choice == 5:
            self._running = False
            print("感谢使用，再见！")

    def _shutdown(self):
        try:
            self.config.record_exit()
        finally:
            self.db.close()

    def _show_recovery_notice(self):
        last_exit = self.config.get_last_exit_time()
        if last_exit:
            print(f"上次退出时间: {_format_time(last_exit)}")
        unfinished = self.db.get_unfinished_battles()
        if unfinished:
            print(f"提示：检测到 {len(unfinished)} 局未完成的对局（可能因异常退出），"
                  "可通过【继续对局】恢复。")

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def start_new_battle(self):
        print("\n-- 开始新对局 --")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回主菜单")
        choice = self._read_choice(3, allow_zero=True)
        if choice == 0:
            return
        if choice == 3:
            self.system_config()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("请选择玩家1（五子棋为黑子先手 / 象棋为红方先手）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", exclude=player1)
        if player2 is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        self._play(game)

    def _play(self, game):
        result = game.run()
        if result == "finished":
            self.player_manager.refresh_levels()
        else:
            print("对局已暂存，可通过【继续对局】恢复。")

    def _select_player(self, prompt, exclude=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{prompt}")
            if not players:
                print("  （暂无玩家）")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} [{player.player_id}] Lv.{player.level}")
            print("  n. 新建玩家    0. 取消")
            raw = input("请输入编号、玩家ID或名称: ").strip()
            if raw == "0":
                return None
            if raw.lower() == "n":
                self._create_player()
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                selected = players[int(raw) - 1]
            else:
                selected = self.player_manager.find_player(raw)
            if selected is None:
                print("未找到该玩家，请重新输入。")
                continue
            if exclude is not None and selected.player_id == exclude.player_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return selected

    def _create_player(self):
        name = input("请输入新玩家名称: ").strip()
        player = self.player_manager.create_player(name)
        if player is None:
            print(f"创建失败：{self.player_manager.last_error}")
        else:
            print(f"玩家 {player.name} 创建成功，ID: {player.player_id}")
        return player

    def continue_battle(self):
        battles = self.db.get_unfinished_battles()
        if not battles:
            print("当前没有可继续的未完成对局。")
            return
        names = {row["player_id"]: row["name"] for row in self.db.get_players()}
        print("\n-- 未完成的对局 --")
        for index, battle in enumerate(battles, 1):
            print(f"{index}. [ID {battle['battle_id']}] {GAME_NAMES.get(battle['game_type'], battle['game_type'])}  "
                  f"{names.get(battle['player1_id'], '未知')} vs {names.get(battle['player2_id'], '未知')}  "
                  f"开始于 {_format_time(battle['start_time'])}  已走 {battle['total_moves']} 步")
        print("0. 返回")
        choice = self._read_choice(len(battles), allow_zero=True)
        if choice == 0:
            return
        game = self._restore_game(battles[choice - 1])
        if game is not None:
            self._play(game)

    def _restore_game(self, battle):
        player1 = self.player_manager.get_player(battle["player1_id"])
        player2 = self.player_manager.get_player(battle["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息已缺失，无法恢复该对局。")
            return None
        snapshot = self.db.get_latest_snapshot(battle["battle_id"])
        if snapshot is not None:
            state = snapshot["state_data"]
        else:
            state = json.dumps({"moves": battle["move_sequence"].split()}, ensure_ascii=False)
        if battle["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        try:
            game.resume(battle["battle_id"], battle["start_time"], state)
        except Exception as exc:
            print(f"恢复对局失败：{exc}")
            return None
        print("对局已恢复。")
        return game

    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            print("暂无历史对局记录。")
            return
        names = {row["player_id"]: row["name"] for row in self.db.get_players()}
        header = ["ID", "类型", "玩家1", "玩家2", "开始时间", "结束时间",
                  "总步数", "胜者", "结果", "状态", "关键走法序列"]
        rows = []
        for battle in battles:
            winner = names.get(battle["winner_id"], "-") if battle["winner_id"] else "-"
            sequence = battle["move_sequence"] or "-"
            if len(sequence) > 40:
                sequence = sequence[:37] + "..."
            rows.append([
                battle["battle_id"],
                GAME_NAMES.get(battle["game_type"], battle["game_type"]),
                names.get(battle["player1_id"], "未知"),
                names.get(battle["player2_id"], "未知"),
                _format_time(battle["start_time"]),
                _format_time(battle["end_time"]),
                battle["total_moves"],
                winner,
                battle["result"] or "-",
                battle["status"],
                sequence,
            ])
        print("\n-- 历史对局记录 --")
        _print_table(header, rows)
        input("按回车键返回主菜单...")

    # ------------------------------------------------------------------
    # data analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n-- 数据分析中心 --")
            print("1. 七日对局活跃度排名")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果（CSV）")
            print("0. 返回主菜单")
            choice = self._read_choice(4, allow_zero=True)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._export_analysis()

    def _choose_game_type(self, allow_all=False):
        print("游戏类型：1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else "") + "  0. 取消")
        limit = 3 if allow_all else 2
        choice = self._read_choice(limit, allow_zero=True)
        if choice == 0:
            return "cancel"
        if choice == 1:
            return "gomoku"
        if choice == 2:
            return "xiangqi"
        return None

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(ACTIVITY_WINDOW_DAYS)
        print(f"\n-- 最近{ACTIVITY_WINDOW_DAYS}天对局活跃度排名 --")
        if not ranking:
            print("近期暂无对局记录。")
            return
        for index, (name, count) in enumerate(ranking, 1):
            print(f"第{index}名: {name}  对局数 {count}")

    def _show_win_rates(self):
        game_type = self._choose_game_type(allow_all=True)
        if game_type == "cancel":
            return
        if game_type is None:
            game_type = None  # all games
        print("统计周期：1. 周  2. 月")
        period_choice = self._read_choice(2)
        period = "weekly" if period_choice == 1 else "monthly"
        raw_level = input("对手等级过滤（直接回车表示不限）: ").strip()
        opponent_level = int(raw_level) if raw_level.isdigit() else None
        rows = self.analytics.get_win_rate_report(game_type, period, opponent_level)
        print(f"\n-- 分周期胜率统计（{'每周' if period == 'weekly' else '每月'}）--")
        if not rows:
            print("暂无已完成的对局数据。")
        else:
            table = [
                [r["player_name"], GAME_NAMES.get(r["game_type"], r["game_type"]), r["period"],
                 r["opponent_level"], r["battles"], r["wins"], f"{r['win_rate'] * 100:.2f}%"]
                for r in rows
            ]
            _print_table(["玩家", "类型", "周期", "对手等级", "对局数", "胜场", "胜率"], table)
        print("\n-- 总体胜率 --")
        for player in self.player_manager.list_players():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"{player.name}: {rate * 100:.2f}%")

    def _show_heatmap(self):
        game_type = self._choose_game_type()
        if game_type in (None, "cancel"):
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print()
        print(heatmap.ascii_output)
        print("\n-- 高频走法序列（序列模式挖掘）--")
        if not heatmap.patterns:
            print("暂无满足最小支持度的序列模式。")
        for pattern in heatmap.patterns:
            print(f"{pattern.sequence}  (支持度 {pattern.support})")

    def _export_analysis(self):
        print("导出内容：1. 七日对局活跃度排名  2. 分周期胜率统计  0. 取消")
        choice = self._read_choice(2, allow_zero=True)
        if choice == 0:
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == 1:
            default_path = os.path.join(PROJECT_ROOT, "exports", f"activity_{stamp}.csv")
        else:
            default_path = os.path.join(PROJECT_ROOT, "exports", f"winrate_{stamp}.csv")
        raw_path = input(f"导出路径（回车使用 {default_path}）: ").strip()
        path = raw_path or default_path
        if choice == 1:
            result = self.analytics.export_activity_ranking_csv(path, ACTIVITY_WINDOW_DAYS)
        else:
            game_type = self._choose_game_type(allow_all=True)
            if game_type == "cancel":
                return
            print("统计周期：1. 周  2. 月")
            period = "weekly" if self._read_choice(2) == 1 else "monthly"
            result = self.analytics.export_win_rate_csv(path, game_type, period)
        print(f"导出成功：{result.file_path}")

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            style = DISPLAY_STYLE_NAMES.get(self.config.get_display_style(), "标准")
            print("\n-- 系统配置 --")
            print("1. 玩家管理")
            print(f"2. 切换棋盘显示样式（当前: {style}）")
            print("3. 清空所有系统数据")
            print("0. 返回")
            choice = self._read_choice(3, allow_zero=True)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_display_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n-- 玩家管理 --")
            if not players:
                print("（暂无玩家）")
            for player in players:
                print(f"  {player.player_id}  {player.name}  Lv.{player.level}")
            print(f"（当前 {len(players)}/{PlayerManager.max_players}）")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_choice(2, allow_zero=True)
            if choice == 0:
                return
            if choice == 1:
                self._create_player()
            else:
                key = input("请输入要删除的玩家ID或名称: ").strip()
                player = self.player_manager.find_player(key)
                if player is None:
                    print("未找到该玩家。")
                    continue
                confirm = input(f"确认删除玩家 {player.name}？(y/n): ").strip().lower()
                if confirm == "y" and self.player_manager.delete_player(player.player_id):
                    print("玩家已删除。")

    def _switch_display_style(self):
        current = DISPLAY_STYLE_NAMES.get(self.config.get_display_style(), "标准")
        print(f"\n当前显示样式：{current}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._read_choice(3, allow_zero=True)
        if choice == 0:
            return
        if self.config.set_display_style(DISPLAY_STYLES[choice - 1]):
            print(f"显示样式已切换为：{DISPLAY_STYLE_NAMES[DISPLAY_STYLES[choice - 1]]}")

    def _clear_all_data(self):
        confirm = input("该操作将删除所有玩家、对局、日志与配置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，恢复为默认状态。")
