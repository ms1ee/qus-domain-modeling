"""Command line application: main menu, battle flow, data center and system configuration."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "battle_records.db")
MENU_ITEMS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    def __init__(self, db_path=DB_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    def close(self):
        self.db.close()

    # ----- input helpers -----
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_int(self, prompt, low, high):
        while True:
            raw = self._ask(prompt)
            if not raw.isdigit():
                print("输入错误：请输入数字编号。")
                continue
            value = int(raw)
            if low <= value <= high:
                return value
            print(f"输入错误：请输入 {low}-{high} 之间的编号。")

    def _create_game(self, game_type, player1, player2):
        cls = GomokuGame if game_type == "gomoku" else XiangqiGame
        return cls(player1, player2, self.db, self.config)

    # ----- main loop -----
    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        unfinished = len(self.db.get_unfinished_games())
        if unfinished:
            print(f"检测到 {unfinished} 局未完成对局，可通过【继续对局】恢复。")
        while True:
            print("\n==== 主菜单 ====")
            for index, item in enumerate(MENU_ITEMS, 1):
                print(f"{index}. {item}")
            choice = self._ask_int("请输入功能编号: ", 1, 5)
            if choice == 1:
                self.new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                print("感谢使用，再见！")
                break

    # ----- battle -----
    def new_battle(self):
        print("\n请选择对战项目:\n1. 五子棋\n2. 中国象棋\n0. 返回")
        choice = self._ask_int("请输入编号: ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("玩家1", None)
        if player1 is None:
            return
        player2 = self._select_player("玩家2", player1)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.run()

    def _select_player(self, label, exclude):
        while True:
            players = self.players.list_players()
            print(f"\n--- 选择{label} ---")
            if not players:
                print("（暂无玩家，请先新建玩家）")
            for index, player in enumerate(players, 1):
                print(f"{index}. {player.name} (ID {player.player_id})")
            raw = self._ask("输入编号选择 / n新建玩家 / s系统配置 / b返回: ").lower()
            if raw == "b":
                return None
            if raw == "s":
                self.system_config_menu()
                continue
            if raw == "n":
                created = self._create_player_interactive()
                if created is None:
                    continue
                if exclude is not None and created.player_id == exclude.player_id:
                    print("错误：两名玩家不能相同。")
                    continue
                return created
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                chosen = players[int(raw) - 1]
                if exclude is not None and chosen.player_id == exclude.player_id:
                    print("错误：两名玩家不能相同，请重新选择。")
                    continue
                return chosen
            print("输入错误：请输入有效的玩家编号或指令。")

    def _create_player_interactive(self):
        name = self._ask("请输入新玩家名称(1-20字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print(f"玩家 {player.name} 创建成功（ID {player.player_id}）。")
        return player

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("没有未完成的对局。")
            return
        print("\n--- 未完成对局 ---")
        for index, rec in enumerate(records, 1):
            print(f"{index}. [{GAME_NAMES.get(rec.game_type, rec.game_type)}] "
                  f"{self.db.get_player_name(rec.player1_id)} vs {self.db.get_player_name(rec.player2_id)} "
                  f"开始于 {_fmt_time(rec.start_time)} 已走 {rec.total_moves} 步")
        choice = self._ask_int("请输入要恢复的编号(0返回): ", 0, len(records))
        if choice == 0:
            return
        record = records[choice - 1]
        player1 = self.players.get_player(record.player1_id)
        player2 = self.players.get_player(record.player2_id)
        if player1 is None or player2 is None:
            print("无法恢复：对局中的玩家已被删除。")
            return
        game = self._create_game(record.game_type, player1, player2)
        try:
            game.resume(record)
        except ValueError as exc:
            print(f"恢复失败: {exc}")
            return
        game.run()

    # ----- history -----
    def view_history(self):
        records = self.db.get_all_games()
        if not records:
            print("暂无历史对局记录。")
            return
        print("\n编号 项目     玩家1         玩家2         开始时间             结束时间             步数 胜者         状态")
        for rec in records:
            winner = self.db.get_player_name(rec.winner_id) if rec.winner_id is not None else "-"
            print(f"{rec.game_id:<4} {GAME_NAMES.get(rec.game_type, rec.game_type):<8} "
                  f"{self.db.get_player_name(rec.player1_id):<13} {self.db.get_player_name(rec.player2_id):<13} "
                  f"{_fmt_time(rec.start_time):<20} {_fmt_time(rec.end_time):<20} "
                  f"{rec.total_moves:<4} {winner:<12} {rec.status}")
        game_id = self._ask_int("输入编号查看详细走法与操作日志(0返回): ", 0, max(r.game_id for r in records))
        if game_id == 0:
            return
        rec = self.db.get_game(game_id)
        if rec is None:
            print("未找到该对局。")
            return
        print(f"\n走法序列: {rec.move_sequence or '（无）'}")
        print("操作日志:")
        for ts, action, detail in self.db.get_operation_logs(game_id):
            print(f"  {_fmt_time(ts)}  {action}  {detail}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n==== 数据分析中心 ====")
            print("1. 7日对战频次排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = self._ask_int("请输入编号: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_results()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n--- 近7日对战频次排行 ---")
        if not ranking:
            print("近7日内没有对战记录。")
            return
        for index, (name, count) in enumerate(ranking, 1):
            print(f"第{index}名  {name}  对局数: {count}")

    def _choose_game_type(self, allow_all=True):
        print("对战项目: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask_int("请输入编号: ", 1, 3)
        return {1: None, 2: "gomoku", 3: "xiangqi"}[choice]

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for index, player in enumerate(players, 1):
            print(f"{index}. {player.name}")
        choice = self._ask_int("请选择玩家编号(0返回): ", 0, len(players))
        if choice == 0:
            return
        player = players[choice - 1]
        game_type = self._choose_game_type()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总体胜率: {rate:.2%}")
        print("\n-- 按周/月统计 --")
        print("1. 按月  2. 按周")
        period = "monthly" if self._ask_int("请选择统计周期: ", 1, 2) == 1 else "weekly"
        for label, games, wins, period_rate in self.analytics.get_win_rate_by_period(
                player.player_id, period, game_type):
            print(f"{label}: 对局 {games}, 胜 {wins}, 胜率 {period_rate:.2%}")
        print("\n-- 按对手水平统计 --")
        for level, (games, wins, level_rate) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print(f"{level}: 对局 {games}, 胜 {wins}, 胜率 {level_rate:.2%}")

    def _show_heatmap(self):
        print("对战项目: 1. 五子棋  2. 中国象棋")
        game_type = "gomoku" if self._ask_int("请输入编号: ", 1, 2) == 1 else "xiangqi"
        depth_raw = self._ask("统计前几手开局(默认6): ")
        depth = int(depth_raw) if depth_raw.isdigit() and int(depth_raw) > 0 else 6
        grid = self.analytics.get_opening_heatmap(game_type, depth)
        print(f"\n--- 开局热力图（前{depth}手） ---")
        print(AnalyticsCenter.render_heatmap(grid, game_type))
        sequences = self.analytics.mine_frequent_sequences(game_type, depth)
        print("\n--- 高频走法序列 ---")
        if not sequences:
            print("暂无满足支持度阈值的高频序列。")
        for seq, support in sequences:
            print(f"{' -> '.join(seq)}  (出现 {support} 局)")

    def _export_results(self):
        directory = self._ask("导出目录(直接回车为当前目录): ") or "."
        if not os.path.isdir(directory):
            print("目录不存在。")
            return
        ranking_path = self.analytics.export_ranking_csv(os.path.join(directory, "activity_ranking_7d.csv"))
        win_path = self.analytics.export_win_rate_csv(os.path.join(directory, "win_rates.csv"))
        heat_path = self.analytics.export_heatmap_csv(os.path.join(directory, "opening_heatmap_gomoku.csv"), "gomoku")
        seq_path = self.analytics.export_sequences_csv(os.path.join(directory, "opening_sequences_gomoku.csv"), "gomoku")
        print("导出完成:")
        for path in (ranking_path, win_path, heat_path, seq_path):
            print(f"  {path}")

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            print("\n==== 系统配置 ====")
            print(f"当前棋盘显示样式: {STYLE_NAMES.get(self.config.get_board_style(), '标准')}")
            print("1. 切换棋盘显示样式")
            print("2. 玩家管理")
            print("3. 清空全部系统数据")
            print("0. 返回")
            choice = self._ask_int("请输入编号: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._change_style()
            elif choice == 2:
                self._manage_players()
            else:
                self._clear_all()

    def _change_style(self):
        print("1. 紧凑  2. 标准  3. 扩展")
        choice = self._ask_int("请选择样式: ", 1, 3)
        style = BOARD_STYLES[choice - 1]
        if self.config.set_board_style(style):
            print(f"已切换为{STYLE_NAMES[style]}模式。")
        else:
            print("保存配置失败。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家管理 ---")
            for index, player in enumerate(players, 1):
                print(f"{index}. {player.name} (ID {player.player_id})")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_int("请输入编号: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            else:
                if not players:
                    print("暂无玩家可删除。")
                    continue
                index = self._ask_int("请输入要删除的玩家编号(0取消): ", 0, len(players))
                if index == 0:
                    continue
                target = players[index - 1]
                if self.players.delete_player(target.player_id):
                    print(f"已删除玩家 {target.name}。")
                else:
                    print("删除失败。")

    def _clear_all(self):
        confirm = self._ask("此操作将清空所有对局、玩家和配置数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("系统数据已清空，已恢复默认设置。")
