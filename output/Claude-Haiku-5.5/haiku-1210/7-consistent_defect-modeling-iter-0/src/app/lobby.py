"""Command line lobby: main menu, battle launching, history, analysis and system configuration."""
from __future__ import annotations

import datetime
import os
import sqlite3

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.base import REASON_NAMES
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLE_NAMES, DISPLAY_STYLES, ConfigManager

MAIN_MENU = """
==================================================
          棋类对战与数据统计系统
==================================================
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
--------------------------------------------------"""

ANALYSIS_MENU = """
== 数据分析中心 ==
1. 玩家近期对局频率排名（滑动窗口）
2. 胜率统计（按类型 / 周期 / 对手等级）
3. 开局热力图
4. 高频走子序列挖掘
5. 导出分析结果（CSV）
0. 返回主菜单"""

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
EXPORT_KINDS = {"1": "ranking", "2": "win_rate", "3": "heatmap", "4": "patterns"}


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    try:
        return datetime.datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return "-"


class Lobby:
    """Top-level interactive controller."""

    def __init__(self, db_path=None, config_path=None, input_func=input, output_func=print):
        self.input = input_func
        self.out = output_func
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- main loop -------------------------------------------------------
    def run(self):
        self._show_recovery_notice()
        try:
            while True:
                self.out(MAIN_MENU)
                choice = self._choose(
                    ("1", "2", "3", "4", "5"),
                    "请输入功能编号(1-5): ",
                    "输入无效，请输入 1 到 5 之间的数字。",
                )
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                else:
                    self.out("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            self.out("\n检测到输入中断，系统正在退出。")
        finally:
            self._save_exit_state()
            self.db.close()

    def _save_exit_state(self):
        try:
            has_unfinished = self.db.get_unfinished_game() is not None
            self.config.mark_exit(has_unfinished)
        except sqlite3.Error:
            pass

    def _show_recovery_notice(self):
        if not self.config.has_unfinished_battle:
            return
        row = self.db.get_unfinished_game()
        if row is None:
            return
        self.out(
            f"检测到上次未完成的对局 #{row['game_id']}（{GAME_NAMES.get(row['game_type'], row['game_type'])}，"
            f"已走 {row['total_moves']} 手），可通过『继续对局』恢复。"
        )

    # ----- input helpers ---------------------------------------------------
    def _ask(self, prompt):
        return self.input(prompt)

    def _choose(self, valid, prompt, error):
        while True:
            text = (self._ask(prompt) or "").strip().lower()
            if text in valid:
                return text
            self.out(error)

    def _ask_int(self, prompt, default, minimum=1):
        while True:
            text = (self._ask(prompt) or "").strip()
            if not text:
                return default
            if text.isdigit() and int(text) >= minimum:
                return int(text)
            self.out(f"输入无效，请输入不小于 {minimum} 的整数。")

    def _pick_game_type(self, allow_all=False):
        options = "1. 五子棋\n2. 中国象棋\n"
        valid = ("1", "2")
        if allow_all:
            options += "0. 全部类型\n"
            valid = ("0", "1", "2")
        choice = self._choose(valid, options + "请选择游戏类型: ", "输入无效，请重新选择。")
        if choice == "0":
            return None
        return "gomoku" if choice == "1" else "xiangqi"

    # ----- battles ---------------------------------------------------------
    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _start_new_battle(self):
        self.out("\n请选择对战类型:\n1. 五子棋\n2. 中国象棋\n3. 系统配置\n0. 返回主菜单")
        choice = self._choose(("0", "1", "2", "3"), "请输入编号: ", "输入无效，请输入 0 到 3 之间的数字。")
        if choice == "0":
            return
        if choice == "3":
            self._system_config()
            return
        player1 = self._select_player("玩家一（先手）")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        game = self._create_game(game_type, player1, player2)
        self._play(game)

    def _continue_battle(self):
        row = self.db.get_unfinished_game()
        if row is None:
            self.out("当前没有未完成的对局。")
            return
        player1 = self._player_or_placeholder(row["player1_id"])
        player2 = self._player_or_placeholder(row["player2_id"])
        game = self._create_game(row["game_type"], player1, player2)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        tokens = (row["move_sequence"] or "").split()
        if not game.load_moves(tokens):
            self.out("对局数据恢复失败，请检查存档。")
            return
        self.out(f"已恢复对局 #{row['game_id']}，共 {len(tokens)} 手。")
        self._play(game)

    def _player_or_placeholder(self, player_id):
        player = self.player_manager.get_player(player_id)
        if player is None:
            return Player(player_id, f"已删除玩家({player_id})")
        return player

    def _play(self, game):
        self.out(f"\n===== {GAME_NAMES.get(game.GAME_TYPE, game.GAME_TYPE)} 对局 =====")
        try:
            game.run(self._ask, self.out)
        except Exception as exc:  # abnormal exit: progress was flushed in run()'s finally block
            self.out(f"对局异常中断（{exc}），当前进度已保存，可通过『继续对局』恢复。")

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            self.out(f"\n== 选择{title} ==")
            for index, player in enumerate(players, 1):
                self.out(f"{index}. {player.name} [{player.player_id}]")
            if not players:
                self.out("（暂无玩家档案）")
            self.out("n. 新建玩家    0. 取消")
            text = (self._ask("请选择: ") or "").strip().lower()
            if text == "0":
                return None
            if text == "n":
                name = self._ask("请输入新玩家名称(1-12 个字符，不可重名): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    self.out("名称无效或已存在，请重试。")
                    continue
                self.out(f"已创建玩家 {player.name} [{player.player_id}]")
                return player
            if text.isdigit() and 1 <= int(text) <= len(players):
                player = players[int(text) - 1]
                if player.player_id == exclude_id:
                    self.out("该玩家已作为另一方选择，请选择其他玩家。")
                    continue
                return player
            self.out("输入无效，请输入列表中的编号。")

    # ----- history ---------------------------------------------------------
    def _view_history(self):
        rows = self.db.list_games()
        if not rows:
            self.out("暂无历史对局数据。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        self.out("\n编号  类型      玩家一        玩家二        开始时间             手数  结果")
        for row in rows:
            self.out(
                f"{row['game_id']:<6}{GAME_NAMES.get(row['game_type'], row['game_type']):<10}"
                f"{names.get(row['player1_id'], row['player1_id']):<14}"
                f"{names.get(row['player2_id'], row['player2_id']):<14}"
                f"{_fmt_time(row['start_time']):<21}{row['total_moves']:<6}"
                f"{self._result_text(row, names)}"
            )
        text = (self._ask("输入对局编号查看详情(回车返回): ") or "").strip()
        if not text:
            return
        if not text.isdigit():
            self.out("编号无效。")
            return
        self._show_game_detail(int(text), names)

    def _result_text(self, row, names):
        if row["status"] != "finished":
            return "进行中"
        if row["winner_id"] is None:
            return "和棋"
        winner = names.get(row["winner_id"], row["winner_id"])
        reason = REASON_NAMES.get(row["end_reason"], row["end_reason"])
        return f"{winner} 胜（{reason}）"

    def _show_game_detail(self, game_id, names):
        row = self.db.get_game(game_id)
        if row is None:
            self.out("未找到该对局。")
            return
        self.out(f"\n对局 #{row['game_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | 状态: {row['status']}")
        self.out(f"玩家: {names.get(row['player1_id'], row['player1_id'])} vs {names.get(row['player2_id'], row['player2_id'])}")
        self.out(f"开始: {_fmt_time(row['start_time'])}  结束: {_fmt_time(row['end_time'])}")
        self.out(f"总手数: {row['total_moves']}  结果: {self._result_text(row, names)}")
        self.out(f"关键走法序列: {row['move_sequence'] or '（无）'}")
        logs = self.db.list_operation_logs(game_id)
        if logs:
            self.out("操作日志:")
            for log in logs:
                self.out(f"  [{_fmt_time(log['timestamp'])}] {log['operation_type']}: {log['detail']}")

    # ----- analysis --------------------------------------------------------
    def _analysis_center(self):
        while True:
            self.out(ANALYSIS_MENU)
            choice = self._choose(
                ("0", "1", "2", "3", "4", "5"),
                "请选择功能编号: ",
                "输入无效，请输入 0 到 5 之间的数字。",
            )
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_patterns()
            else:
                self._export_analysis()

    def _show_ranking(self):
        days = self._ask_int("统计窗口天数(默认 7): ", default=7, minimum=1)
        ranking = self.analytics.get_activity_ranking(days)
        if not ranking:
            self.out("暂无对局数据。")
            return
        self.out(f"最近 {days} 日对局频率排名:")
        for index, (name, count) in enumerate(ranking, 1):
            self.out(f"{index:>3}. {name:<14} {count} 场")

    def _show_win_rates(self):
        game_type = self._pick_game_type(allow_all=True)
        period = "monthly" if self._choose(("1", "2"), "统计周期 1. 周  2. 月: ", "输入无效。") == "2" else "weekly"
        stats = self.analytics.get_win_rate_statistics(game_type, period)
        if not stats:
            self.out("暂无已完成的对局数据。")
        else:
            self.out("周期起始    游戏    对手等级  玩家            对局  胜场  胜率")
            for s in stats:
                self.out(
                    f"{s['period_start']:<12}{GAME_NAMES.get(s['game_type'], s['game_type']):<8}"
                    f"{s['opponent_level']:<10}{s['player_name']:<16}{s['battles']:<6}"
                    f"{s['wins']:<6}{s['win_rate'] * 100:.1f}%"
                )
        self.out("\n玩家总体胜率:")
        for player in self.player_manager.list_players():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            self.out(f"  {player.name:<14} {rate * 100:.1f}%")

    def _show_heatmap(self):
        game_type = self._pick_game_type(allow_all=False)
        grid = self.analytics.get_opening_heatmap(game_type)
        self.out(self.analytics.render_heatmap(grid, game_type))

    def _show_patterns(self):
        game_type = self._pick_game_type(allow_all=True)
        min_support = self._ask_int("最小支持度(默认 2): ", default=2, minimum=1)
        patterns = self.analytics.mine_sequences(game_type, min_support=min_support, max_length=3, top_k=30)
        if not patterns:
            self.out("未发现满足支持度的高频走子序列。")
            return
        self.out("高频走子序列（支持度 = 出现的对局数）:")
        for pattern, support in patterns:
            self.out(f"  {pattern}   [support={support}]")

    def _export_analysis(self):
        self.out("\n导出类型: 1. 频率排名  2. 胜率统计  3. 开局热力图  4. 高频序列")
        choice = self._choose(("1", "2", "3", "4"), "请选择: ", "输入无效。")
        kind = EXPORT_KINDS[choice]
        if kind == "heatmap":
            game_type = self._pick_game_type(allow_all=False)
        else:
            game_type = self._pick_game_type(allow_all=True)
        default_path = os.path.join("analysis_export", f"{kind}.csv")
        path = (self._ask(f"导出文件路径(默认 {default_path}): ") or "").strip() or default_path
        try:
            report = self.analytics.export_report(path, kind, game_type=game_type, days=7, period_type="weekly")
        except (OSError, ValueError) as exc:
            self.out(f"导出失败: {exc}")
            return
        self.out(f"已导出 CSV: {report.file_path}（{report.exported_at:%Y-%m-%d %H:%M:%S}）")

    # ----- system configuration -------------------------------------------
    def _system_config(self):
        while True:
            self.out("\n== 系统配置 ==\n1. 玩家管理\n2. 棋盘显示样式\n3. 清空所有数据\n0. 返回")
            choice = self._choose(("0", "1", "2", "3"), "请选择: ", "输入无效，请输入 0 到 3 之间的数字。")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_display_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            self.out(f"\n当前玩家档案 {len(players)} 个（配置上限 {self.config.max_player_profiles}，超出上限仍可新建）:")
            for index, player in enumerate(players, 1):
                self.out(f"{index}. {player.name} [{player.player_id}]")
            self.out("c. 新建玩家    d. 删除玩家    0. 返回")
            choice = self._choose(("c", "d", "0"), "请选择: ", "输入无效。")
            if choice == "0":
                return
            if choice == "c":
                name = self._ask("请输入新玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    self.out("名称无效或已存在。")
                else:
                    self.out(f"已创建玩家 {player.name} [{player.player_id}]")
            else:
                if not players:
                    self.out("暂无可删除的玩家。")
                    continue
                index = self._ask_int(f"请输入要删除的玩家编号(1-{len(players)}): ", default=0, minimum=1)
                if 1 <= index <= len(players):
                    target = players[index - 1]
                    if self.player_manager.delete_player(target.player_id):
                        self.out(f"已删除玩家 {target.name}")
                else:
                    self.out("编号无效。")

    def _set_display_style(self):
        self.out("\n棋盘显示样式: 1. 紧凑  2. 标准  3. 扩展")
        choice = self._choose(("1", "2", "3"), "请选择: ", "输入无效。")
        style = DISPLAY_STYLES[int(choice) - 1]
        self.config.set_display_style(style)
        self.out(f"显示样式已设置为: {DISPLAY_STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = (self._ask("将清空所有玩家、对局与配置数据，输入 YES 确认: ") or "").strip()
        if confirm != "YES":
            self.out("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.out("所有数据已清空，系统已恢复默认状态。")
