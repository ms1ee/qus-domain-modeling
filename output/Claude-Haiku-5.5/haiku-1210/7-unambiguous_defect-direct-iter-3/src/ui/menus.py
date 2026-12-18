"""Console menus: main lobby, battles, history, analysis and system configuration."""

import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import Player, PlayerManager, MAX_NAME_LENGTH
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from ui.console import read_choice, confirm
from utils.config import ConfigManager, BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}

MAIN_MENU = """
==============================
   棋类对战与数据统计系统
==============================
  1. 开始新对局
  2. 继续对局
  3. 查看历史数据
  4. 数据分析中心
  5. 退出系统
"""


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class MainMenu:
    def __init__(self, db_path, input_func=input, output_func=print):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.player_mgr = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.inp = input_func
        self.out = output_func

    def close(self):
        self.db.close()

    # ------------------------------------------------------------------ #
    # Lobby
    # ------------------------------------------------------------------ #
    def run(self):
        self._report_unfinished()
        while True:
            self.out(MAIN_MENU)
            choice = read_choice("请选择功能 [1-5]: ", range(1, 6), self.inp, self.out)
            if choice == 1:
                self._start_new_battle_menu()
            elif choice == 2:
                self._continue_battle()
            elif choice == 3:
                self._view_history()
            elif choice == 4:
                self._analysis_center()
            else:
                self.out("未完成的对局已保存，系统已退出。")
                break

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            self.out(f"检测到 {count} 局未完成的对局，可在“继续对局”中恢复。")

    # ------------------------------------------------------------------ #
    # Players
    # ------------------------------------------------------------------ #
    def _create_player_interactive(self):
        name = self.inp(f"请输入玩家名称（1-{MAX_NAME_LENGTH} 个字符）: ")
        player = self.player_mgr.create_player(name)
        if player is None:
            self.out("创建失败：名称无效、已存在或玩家数量已达上限。")
        else:
            self.out(f"玩家 {player.name} 创建成功（ID={player.player_id}）。")
        return player

    def _select_player(self, title, exclude=None):
        """Choose a player for a battle; 'n' creates a new one, '0' returns None."""
        while True:
            players = [p for p in self.player_mgr.list_players() if p.player_id != exclude]
            self.out(f"--- {title} ---")
            for i, p in enumerate(players, 1):
                self.out(f"  {i}. {p.name} (ID {p.player_id})")
            self.out("  n. 新建玩家    0. 返回")
            text = self.inp("请输入编号: ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                created = self._create_player_interactive()
                if created is not None and created.player_id != exclude:
                    return created
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                return players[int(text) - 1]
            self.out("输入无效，请输入列表中的编号。")

    def _choose_existing_player(self, title):
        players = self.player_mgr.list_players()
        if not players:
            self.out("暂无玩家，请先创建玩家。")
            return None
        self.out(f"--- {title} ---")
        for i, p in enumerate(players, 1):
            self.out(f"  {i}. {p.name} (ID {p.player_id})")
        self.out("  0. 返回")
        choice = read_choice("请输入编号: ", range(0, len(players) + 1), self.inp, self.out)
        return None if choice == 0 else players[choice - 1]

    def _player_or_placeholder(self, player_id):
        player = self.player_mgr.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家#{player_id}")

    # ------------------------------------------------------------------ #
    # Battles
    # ------------------------------------------------------------------ #
    def _start_new_battle_menu(self):
        while True:
            self.out("\n--- 开始新对局 ---\n  1. 五子棋\n  2. 中国象棋\n  3. 系统配置\n  0. 返回主菜单")
            choice = read_choice("请选择 [0-3]: ", range(0, 4), self.inp, self.out)
            if choice == 0:
                return
            if choice == 1:
                self._play(GomokuGame)
            elif choice == 2:
                self._play(XiangqiGame)
            else:
                self._system_config_menu()

    def _play(self, game_cls):
        p1 = self._select_player("选择玩家一（五子棋黑方 / 象棋红方）")
        if p1 is None:
            return
        p2 = self._select_player("选择玩家二（五子棋白方 / 象棋黑方）", exclude=p1.player_id)
        if p2 is None:
            return
        game = game_cls(p1, p2, self.db, self.config)
        result = game.run(self.inp, self.out)
        if result == "finished":
            self.out("对局已结束，战绩已保存。")
        else:
            self.out("对局已暂存，可通过“继续对局”恢复。")

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self.out("没有未完成的对局。")
            return
        self.out("--- 未完成的对局 ---")
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        for i, g in enumerate(unfinished, 1):
            self.out(f"  {i}. [ID {g['game_id']}] {GAME_NAMES.get(g['game_type'], g['game_type'])} "
                     f"{names.get(g['player1_id'], '?')} vs {names.get(g['player2_id'], '?')} "
                     f"开始于 {_fmt_time(g['start_time'])} 已走 {g['total_moves']} 步")
        self.out("  0. 返回")
        choice = read_choice("请选择对局编号: ", range(0, len(unfinished) + 1), self.inp, self.out)
        if choice == 0:
            return
        row = unfinished[choice - 1]
        p1 = self._player_or_placeholder(row["player1_id"])
        p2 = self._player_or_placeholder(row["player2_id"])
        game_cls = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(p1, p2, self.db, self.config)
        try:
            result = game.run(self.inp, self.out, game_id=row["game_id"])
        except ValueError as exc:
            self.out(f"恢复失败：{exc}")
            return
        if result == "finished":
            self.out("对局已结束，战绩已保存。")
        else:
            self.out("对局已暂存，可再次继续。")

    # ------------------------------------------------------------------ #
    # History
    # ------------------------------------------------------------------ #
    def _view_history(self):
        games = list(reversed(self.db.query_games()))
        if not games:
            self.out("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        self.out(f"共 {len(games)} 局对局记录：")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else (
                "和棋/未定" if g["status"] == "finished" else "-")
            self.out("-" * 60)
            self.out(f"对局ID: {g['game_id']}  游戏类型: {GAME_NAMES.get(g['game_type'], g['game_type'])}  "
                     f"状态: {STATUS_NAMES.get(g['status'], g['status'])}")
            self.out(f"玩家一: {names.get(g['player1_id'], '?')}  玩家二: {names.get(g['player2_id'], '?')}")
            self.out(f"开始时间: {_fmt_time(g['start_time'])}  结束时间: {_fmt_time(g['end_time'])}")
            self.out(f"总步数: {g['total_moves']}  胜者: {winner}")
            sequence = g["move_sequence"] or ""
            if len(sequence) > 120:
                sequence = sequence[:117] + "..."
            self.out(f"关键走法序列: {sequence or '-'}")

    # ------------------------------------------------------------------ #
    # Analysis center
    # ------------------------------------------------------------------ #
    def _analysis_center(self):
        while True:
            self.out("\n--- 数据分析中心 ---\n  1. 近7日活跃度排行\n  2. 胜率统计\n"
                     "  3. 开局模式挖掘与热力图\n  4. 导出分析结果(CSV)\n  0. 返回主菜单")
            choice = read_choice("请选择 [0-4]: ", range(0, 5), self.inp, self.out)
            if choice == 0:
                return
            if choice == 1:
                self._activity_report()
            elif choice == 2:
                self._win_rate_report()
            elif choice == 3:
                self._opening_report()
            else:
                self._export_report()

    def _activity_report(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.out("近7日内没有对局记录。")
            return
        self.out("近7日活跃度排行（滑动窗口对局次数）：")
        for idx, (name, count) in enumerate(ranking, 1):
            self.out(f"  第{idx}名  {name}  对局 {count} 次")

    def _win_rate_report(self):
        player = self._choose_existing_player("选择要统计的玩家")
        if player is None:
            return
        self.out("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋  0. 返回")
        choice = read_choice("请选择 [0-3]: ", range(0, 4), self.inp, self.out)
        if choice == 0:
            return
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self.out(f"{player.name} 总胜率: {rate * 100:.1f}%")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "week", game_type)
        for label, value in weekly.items():
            self.out(f"  周 {label}: {value * 100:.1f}%")
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "month", game_type)
        for label, value in monthly.items():
            self.out(f"  月 {label}: {value * 100:.1f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        for label, value in levels.items():
            self.out(f"  对手{label}: {value * 100:.1f}%")

    def _opening_report(self):
        patterns = self.analytics.get_opening_patterns("gomoku", prefix_len=10,
                                                       min_support=2, max_len=4)
        if not patterns:
            self.out("已结束的五子棋对局数据不足，无法挖掘高频开局序列（至少需要2局）。")
        else:
            self.out("高频开局序列（前10手，PrefixSpan）：")
            for seq, support in patterns[:10]:
                self.out(f"  {' -> '.join(seq)}  (支持度 {support})")
        grid = self.analytics.get_opening_heatmap("gomoku", first_n=10)
        self.out(AnalyticsCenter.render_heatmap(grid))

    def _export_report(self):
        path = self.inp("请输入导出文件路径（默认 analysis_export.csv）: ").strip() or "analysis_export.csv"
        try:
            self.analytics.export_csv(path, days=7)
        except OSError as exc:
            self.out(f"导出失败：{exc}")
            return
        self.out(f"分析结果已导出到 {os.path.abspath(path)}")

    # ------------------------------------------------------------------ #
    # System configuration
    # ------------------------------------------------------------------ #
    def _system_config_menu(self):
        while True:
            self.out("\n--- 系统配置 ---\n  1. 玩家管理\n  2. 切换棋盘显示模式\n"
                     "  3. 清空所有数据\n  0. 返回")
            choice = read_choice("请选择 [0-3]: ", range(0, 4), self.inp, self.out)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._change_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_mgr.list_players()
            self.out("--- 玩家管理 ---")
            if not players:
                self.out("  （暂无玩家）")
            for p in players:
                self.out(f"  ID {p.player_id}: {p.name}")
            self.out("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = read_choice("请选择 [0-2]: ", range(0, 3), self.inp, self.out)
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            else:
                target = self._choose_existing_player("选择要删除的玩家")
                if target is None:
                    continue
                if confirm(f"确认删除玩家 {target.name}？(y/n): ", self.inp):
                    if self.player_mgr.delete_player(target.player_id):
                        self.out("玩家已删除。")
                    else:
                        self.out("删除失败。")
                else:
                    self.out("已取消删除。")

    def _change_board_style(self):
        names = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}
        self.out(f"当前棋盘显示模式: {names.get(self.config.get_board_style())}")
        self.out("  1. 紧凑 (compact)  2. 标准 (standard)  3. 展开 (expanded)  0. 返回")
        choice = read_choice("请选择 [0-3]: ", range(0, 4), self.inp, self.out)
        if choice == 0:
            return
        style = list(BOARD_STYLES)[choice - 1]
        if self.config.set_board_style(style):
            self.out(f"棋盘显示模式已切换为 {names[style]}。")
        else:
            self.out("切换失败。")

    def _clear_all_data(self):
        self.out("警告：此操作将清空所有玩家、对局记录并恢复默认配置，且不可恢复。")
        if self.inp("请输入 YES 确认清空: ").strip() != "YES":
            self.out("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self.out("所有数据已清空，系统已恢复为默认状态。")
