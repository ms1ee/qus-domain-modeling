"""Command line entry point: menu, battle flow, history, analysis and configuration."""

import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, VALID_BOARD_STYLES

DEFAULT_DB_PATH = "board_game.db"
DEFAULT_CONFIG_PATH = "board_game_config.json"

MAIN_MENU = [
    "开始新对局 (Start New Battle)",
    "继续对局 (Continue Battle)",
    "查看历史数据 (View Historical Data)",
    "数据分析中心 (Data Analysis Center)",
    "退出系统 (Exit System)",
]


def _fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class BoardGameApp:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=DEFAULT_CONFIG_PATH):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------
    # input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask_index(prompt, max_value):
        """Return an int in [0, max_value], or None (after printing an error)."""
        raw = input(prompt).strip()
        if raw.isdecimal() and 0 <= int(raw) <= max_value:
            return int(raw)
        print(f"输入无效，请输入 0 到 {max_value} 之间的数字。")
        return None

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} (ID {player.player_id})")
            print("  n. 新建玩家    0. 取消")
            raw = input("请输入编号: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                name = input("请输入玩家名称(1-12字符): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复、过长，或玩家数量已达上限(20)。")
                    continue
                return player
            if raw.isdecimal() and 1 <= int(raw) <= len(players):
                chosen = players[int(raw) - 1]
                if exclude_id is not None and chosen.player_id == exclude_id:
                    print("该玩家已作为对手选中，请选择其他玩家。")
                    continue
                return chosen
            print("输入无效，请输入列表中的编号。")

    def _pick_existing_player(self, title):
        players = self.player_manager.list_players()
        if not players:
            print("当前没有玩家，请先在系统配置中创建玩家。")
            return None
        print(f"\n{title}")
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} (ID {player.player_id})")
        index = self._ask_index("请输入编号(0取消): ", len(players))
        if not index:
            return None
        return players[index - 1]

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def _report_unfinished(self):
        count = len(self.db.get_ongoing_games())
        if count:
            print(f"检测到 {count} 场未完成对局，可通过「继续对局」恢复。")
        if not self.config.was_clean_exit():
            print("上次系统未正常退出，已通过自动保存恢复对局记录。")

    def _print_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        for index, item in enumerate(MAIN_MENU, 1):
            print(f"  {index}. {item}")
        print("  c. 系统配置 (System Configuration)")

    def _read_menu_choice(self):
        raw = input("请选择功能编号 (1-5，或输入 c 进入系统配置): ").strip().lower()
        if raw in ("1", "2", "3", "4", "5", "c"):
            return raw
        print("输入无效，请输入 1 到 5 之间的数字（或 c 进入系统配置）。")
        return None

    def run(self):
        self._report_unfinished()
        self.config.set_clean_exit(False)
        while True:
            self._print_menu()
            choice = self._read_menu_choice()
            if choice is None:
                continue
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "c":
                self.system_config_menu()
            elif choice == "5":
                break
        self.config.set_clean_exit(True)
        self.db.close()
        print("系统已退出，感谢使用！")

    # ------------------------------------------------------------------
    # battles
    # ------------------------------------------------------------------
    def _run_game(self, game):
        game.play()
        if game.finished:
            if game.winner is None:
                print("对局结束：和棋。")
            else:
                print(f"对局结束，胜者：{game.winner.name}")
        else:
            print("对局已暂存。")

    def start_new_battle(self):
        print("\n选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        index = self._ask_index("请输入编号: ", 2)
        if not index:
            return
        player1 = self._select_player("选择玩家1（五子棋为黑棋先手 / 象棋为红方）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2（对手）", exclude_id=player1.player_id)
        if player2 is None:
            return
        if index == 1:
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        ongoing = self.db.get_ongoing_games()
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("\n未完成对局列表:")
        for index, rec in enumerate(ongoing, 1):
            kind = "五子棋" if rec["game_type"] == "gomoku" else "中国象棋"
            print(f"  {index}. 对局#{rec['game_id']} {kind} "
                  f"{names.get(rec['player1_id'], '?')} vs {names.get(rec['player2_id'], '?')} "
                  f"已走{rec['total_moves']}步 开始于 {_fmt_time(rec['start_time'])}")
        index = self._ask_index("请输入要继续的对局编号(0取消): ", len(ongoing))
        if not index:
            return
        rec = ongoing[index - 1]
        player1 = self.player_manager.get_player(rec["player1_id"])
        player2 = self.player_manager.get_player(rec["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        if rec["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.game_id = rec["game_id"]
        game.start_time = rec["start_time"]
        tokens = rec["move_sequence"].split()
        try:
            game.replay(tokens)
        except ValueError as error:
            print(f"对局记录损坏，无法恢复: {error}")
            return
        print(f"已恢复对局#{rec['game_id']}，共 {len(tokens)} 步。")
        self._run_game(game)

    # ------------------------------------------------------------------
    # history
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.get_finished_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\n历史对局列表:")
        print(f"{'ID':>4} {'类型':<8} {'玩家1(红/黑)':<14} {'玩家2':<14} "
              f"{'开始时间':<17} {'结束时间':<17} {'步数':>4} {'胜者':<12} {'备注'}")
        for rec in games:
            kind = "五子棋" if rec["game_type"] == "gomoku" else "中国象棋"
            winner = names.get(rec["winner_id"], "和棋") if rec["winner_id"] else "和棋"
            print(f"{rec['game_id']:>4} {kind:<8} {names.get(rec['player1_id'], '?'):<14} "
                  f"{names.get(rec['player2_id'], '?'):<14} {_fmt_time(rec['start_time']):<17} "
                  f"{_fmt_time(rec['end_time']):<17} {rec['total_moves']:>4} "
                  f"{winner:<12} {rec['result_note']}")
        print("关键走法序列(前20步):")
        for rec in games:
            tokens = rec["move_sequence"].split()[:20]
            print(f"  #{rec['game_id']}: {' '.join(tokens)}")

    # ------------------------------------------------------------------
    # analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("  1. 7日对局频次排名")
            print("  2. 玩家胜率统计（类型/周期/对手等级）")
            print("  3. 开局热力图与高频走法序列")
            print("  4. 导出分析结果 (CSV)")
            print("  0. 返回")
            choice = self._ask_index("请选择: ", 4)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_opening_analysis()
            elif choice == 4:
                self._export_analysis()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天内没有对局记录。")
            return
        print("\n最近7天对局频次排名:")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"  {index:>2}. {name:<14} {count} 场")

    def _show_win_rates(self):
        player = self._pick_existing_player("选择要统计的玩家:")
        if player is None:
            return
        print("类型: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask_index("请选择: ", 3)
        if not choice:
            return
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 总胜率: {rate:.2%}")
        for period in ("weekly", "monthly"):
            print(f"-- 按{'周' if period == 'weekly' else '月'}统计 --")
            rows = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not rows:
                print("  暂无数据")
            for label, wins, total, rate_value in rows:
                print(f"  {label}: {wins}/{total} 胜率 {rate_value:.2%}")
        print("-- 按对手等级统计 --")
        for level, (wins, total, rate_value) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            label = "强对手" if level == "strong" else "弱对手"
            print(f"  {label}: {wins}/{total} 胜率 {rate_value:.2%}")

    def _show_opening_analysis(self):
        prefix_len = 6
        grid = self.analytics.build_opening_heatmap("gomoku", prefix_len)
        print(f"\n五子棋开局热力图（前{prefix_len}手落点频次）:")
        print(self.analytics.render_heatmap(grid))
        sequences = self.analytics.get_opening_sequences("gomoku", prefix_len)
        patterns = self.analytics.mine_sequence_patterns(sequences, min_support=2)
        print("高频开局走法序列（频繁序列模式挖掘）:")
        if not patterns:
            print("  暂无满足最小支持度的序列模式。")
        for pattern, support in patterns[:10]:
            print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export_analysis(self):
        print("导出内容: 1. 7日对局频次排名  2. 玩家胜率统计")
        choice = self._ask_index("请选择: ", 2)
        if not choice:
            return
        default_name = f"analysis_{int(time.time())}.csv"
        path = input(f"请输入导出文件名(默认 {default_name}): ").strip() or default_name
        try:
            if choice == 1:
                self.analytics.export_activity_csv(path, 7)
            else:
                self.analytics.export_win_rate_csv(path)
        except OSError as error:
            print(f"导出失败: {error}")
            return
        print(f"已导出到 {os.path.abspath(path)}")

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_config_menu(self):
        while True:
            print("\n--- 系统配置 ---")
            print(f"  当前棋盘显示风格: {self.config.get_board_style()}")
            print("  1. 切换棋盘显示风格 (compact/standard/expanded)")
            print("  2. 玩家管理")
            print("  3. 清空全部系统数据")
            print("  0. 返回")
            choice = self._ask_index("请选择: ", 3)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._change_style()
            elif choice == 2:
                self._manage_players()
            elif choice == 3:
                self._clear_all_data()

    def _change_style(self):
        print("1. compact  2. standard  3. expanded")
        index = self._ask_index("请选择风格: ", 3)
        if not index:
            return
        style = VALID_BOARD_STYLES[index - 1]
        if self.config.set_board_style(style):
            print(f"棋盘显示风格已切换为 {style}。")
        else:
            print("切换失败。")

    def _manage_players(self):
        while True:
            print("\n--- 玩家管理 ---")
            print("  1. 查看玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = self._ask_index("请选择: ", 3)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  ID {player.player_id}: {player.name}")
            elif choice == 2:
                name = input("请输入玩家名称(1-12字符): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复、过长，或玩家数量已达上限(20)。")
                else:
                    print(f"已创建玩家 {player.name} (ID {player.player_id})。")
            elif choice == 3:
                raw = input("请输入要删除的玩家ID(0取消): ").strip()
                if not raw.isdecimal():
                    print("输入无效，请输入数字ID。")
                    continue
                if int(raw) == 0:
                    continue
                if self.player_manager.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")

    def _clear_all_data(self):
        confirm = input("此操作将清空全部对局与玩家数据并恢复默认配置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("系统数据已清空，配置已恢复默认。")


def main():
    app = BoardGameApp(DEFAULT_DB_PATH, DEFAULT_CONFIG_PATH)
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到异常退出，未完成对局已保存。")
        app.db.close()


if __name__ == "__main__":
    main()
