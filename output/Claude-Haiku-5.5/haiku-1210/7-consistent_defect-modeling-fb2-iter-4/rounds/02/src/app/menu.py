"""Command line user interface: main menu, battle sessions, history, analysis and configuration."""
from __future__ import annotations

import datetime
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, ConfigManager

MAIN_MENU = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
YES_ANSWERS = ("y", "yes", "是")


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Application:
    """Top-level controller of the command line application."""

    def __init__(self, db_path=None, input_func=input):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._input = input_func
        self.active_game = None

    # ----- helpers -----
    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"{player_id}(已删除)")

    # ----- main loop -----
    def run(self):
        self._check_previous_session()
        self.db.set_state("clean_exit", "0")
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("请选择功能编号(1-5)，或输入 c 进入系统配置: ")
                if choice.lower() == "c":
                    self.config_menu()
                    continue
                if not choice.isdigit() or not 1 <= int(choice) <= len(MAIN_MENU):
                    print("输入无效：请输入 1 到 5 之间的数字。")
                    continue
                index = int(choice)
                if index == 1:
                    self.start_new_battle()
                elif index == 2:
                    self.continue_battle()
                elif index == 3:
                    self.view_history()
                elif index == 4:
                    self.analysis_center()
                else:
                    break
        except (KeyboardInterrupt, EOFError):
            print()
        finally:
            self.db.set_state("clean_exit", "1")
            self.db.close()
        print("感谢使用，再见！")

    def _print_main_menu(self):
        print("\n=============== 棋类对战与数据统计系统 ===============")
        for index, title in enumerate(MAIN_MENU, 1):
            print(f"  {index}. {title}")

    def _check_previous_session(self):
        if self.db.get_state("clean_exit") == "0":
            unfinished = self.db.list_games("ongoing")
            if unfinished:
                print(f"提示：上次未正常退出，系统已保留 {len(unfinished)} 局未完成对局，"
                      "可通过【继续对局】恢复。")

    # ----- battles -----
    def _choose_game_type(self):
        while True:
            print("请选择棋类：1. 五子棋  2. 中国象棋  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print("输入无效，请输入 0、1 或 2。")

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            if not players:
                print("  （暂无玩家档案）")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name}（ID: {player.player_id}）")
            print("  n. 新建玩家    0. 返回")
            choice = self._ask("请输入序号: ").lower()
            if choice == "0":
                return None
            if choice == "n":
                name = self._ask("请输入玩家名称（1-20字符，不可重复）: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"已创建玩家 {player.name}（ID: {player.player_id}）")
                return player
            if not choice.isdigit() or not 1 <= int(choice) <= len(players):
                print("输入无效，请重新选择。")
                continue
            player = players[int(choice) - 1]
            if player.player_id == exclude:
                print("该玩家已是对手，请选择其他玩家。")
                continue
            return player

    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        first = self._select_player("请选择先手玩家（五子棋为黑方，象棋为红方）")
        if first is None:
            return
        second = self._select_player("请选择后手玩家", exclude=first.player_id)
        if second is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(first, second, self.db, self.config)
        else:
            game = XiangqiGame(first, second, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        games = self.db.list_games("ongoing")
        if not games:
            print("当前没有未完成的对局。")
            return
        names = self._name_map()
        print("\n未完成对局列表：")
        for index, row in enumerate(games, 1):
            print(f"  {index}. #{row['game_id']} {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])}  开始于 {_fmt_time(row['start_time'])}")
        choice = self._ask("请选择要继续的对局序号（0 返回）: ")
        if not choice.isdigit() or not 0 <= int(choice) <= len(games):
            print("输入无效。")
            return
        if int(choice) == 0:
            return
        row = games[int(choice) - 1]
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        if row["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        try:
            game.restore(row["game_id"])
        except ValueError as exc:
            print(f"对局恢复失败：{exc}")
            return
        print(f"已恢复对局 #{row['game_id']}，当前已走 {len(game.recorder.entries)} 步。")
        self._play(game)

    def _play(self, game):
        self.active_game = game
        try:
            status = game.run()
        finally:
            self.active_game = None
            if game.started and not game.finished:
                game.suspend()
        if game.finished:
            print("对局已结束，记录已保存。")
        elif status == "suspended":
            print("对局已保存，可通过【继续对局】恢复。")

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("\n编号 | 棋类 | 对局双方 | 开始时间 | 结束时间 | 步数 | 结果 | 状态")
        for row in games:
            print(f"#{row['game_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                  f"{names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])} | "
                  f"{_fmt_time(row['start_time'])} | {_fmt_time(row['end_time'])} | "
                  f"{row['total_moves']} | {row['result'] or '-'} | {row['status']}")
        choice = self._ask("输入对局编号查看详情与操作日志（回车返回）: ")
        if not choice.isdigit():
            return
        detail = self.db.get_game(int(choice))
        if detail is None:
            print("未找到该对局。")
            return
        print(f"关键走法序列: {detail['move_sequence'] or '（无）'}")
        for log in self.db.get_operation_logs(detail["game_id"]):
            print(f"  [{_fmt_time(log['timestamp'])}] {log['operation_type']}: {log['description']}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n=============== 数据分析中心 ===============")
            print("  1. 近7天对战频次排行")
            print("  2. 胜率统计")
            print("  3. 高频走法序列与开局热力图")
            print("  4. 导出分析结果（CSV）")
            print("  0. 返回")
            choice = self._ask("请选择功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_patterns_and_heatmap()
            elif choice == "4":
                self._export()
            else:
                print("输入无效，请输入 0 到 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("近7天对战频次排行（滑动窗口）：")
        print("排名 | 玩家 | 对战次数")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4} | {name} | {count}")

    def _show_win_rates(self):
        period = self._ask("统计周期 weekly(周) / monthly(月)，回车默认 monthly: ").lower() or "monthly"
        if period not in ("weekly", "monthly"):
            print("输入无效，使用 monthly。")
            period = "monthly"
        print("\n玩家总体胜率：")
        for player in self.players.list_players():
            for game_type in (None, "gomoku", "xiangqi"):
                rate = self.analytics.get_win_rate(player.player_id, game_type)
                label = GAME_NAMES.get(game_type, "全部")
                print(f"  {player.name} [{label}]: {rate:.2%}")
        rows = self.analytics.win_rate_statistics(period)
        if rows:
            print(f"\n分时段胜率（{period}，按对手水平）：")
            for row in rows:
                print(f"  {row['player_name']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                      f"{row['period']} | 对手{row['opponent_level']} | "
                      f"{row['wins']}/{row['games']} = {row['win_rate']:.2%}")

    def _show_patterns_and_heatmap(self):
        patterns = self.analytics.mine_sequence_patterns(min_support=0.3)
        print("\n高频走法序列（开局阶段，PrefixSpan 挖掘）：")
        if not patterns:
            print("  暂无满足支持度的序列（需要更多已完成的五子棋对局）。")
        for pattern in patterns[:10]:
            print(f"  {pattern['pattern_id']}: {pattern['move_sequence']}  "
                  f"频次={pattern['frequency']} 支持度={pattern['support']:.2%}")
        print()
        print(self.analytics.render_heatmap(self.analytics.build_opening_heatmap()))

    def _export(self):
        default = os.path.join(self.config.get_export_dir(),
                               f"analysis_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        path = self._ask(f"导出文件路径（回车默认 {default}）: ") or default
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ----- configuration -----
    def config_menu(self):
        while True:
            print("\n=============== 系统配置 ===============")
            print("  1. 玩家管理")
            print(f"  2. 棋盘显示样式（当前: {STYLE_NAMES.get(self.config.get_display_style())}）")
            print("  3. 清空全部数据（恢复默认状态）")
            print("  0. 返回")
            choice = self._ask("请选择功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._style_setting()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入无效，请输入 0 到 3 之间的数字。")

    def _player_management(self):
        while True:
            players = self.players.list_players()
            print(f"\n玩家档案（{len(players)} 个，快速选择上限 {self.config.get_max_player_profiles()}）：")
            for player in players:
                print(f"  {player.player_id}  {player.name}")
            print("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                print(f"已创建 {player.name}（ID: {player.player_id}）" if player
                      else "创建失败：名称为空、过长或已存在。")
            elif choice == "2":
                player_id = self._ask("请输入要删除的玩家 ID: ")
                print("删除成功。" if self.players.delete_player(player_id) else "未找到该玩家。")
            else:
                print("输入无效。")

    def _style_setting(self):
        print("请选择棋盘显示样式：1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._ask("请输入编号: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping and mapping[choice] in DISPLAY_STYLES:
            self.config.set_display_style(mapping[choice])
            print(f"已切换为 {STYLE_NAMES[mapping[choice]]} 模式。")
        elif choice != "0":
            print("输入无效。")

    def _clear_all(self):
        answer = self._ask("此操作将清空所有玩家与对局数据，输入 YES 确认: ")
        if answer != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("系统数据已清空，配置已恢复默认。")
