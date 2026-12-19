"""Command line lobby: main menu, battle setup, history and analysis screens."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋 Gomoku", "xiangqi": "中国象棋 Xiangqi"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑 compact", "standard": "标准 standard", "expanded": "展开 expanded"}


def _time_text(stamp):
    if not stamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))


class GameApp:
    """Top-level application controller."""

    def __init__(self, db_path=None):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ---------- entry ----------
    def run(self):
        try:
            self._recover_unfinished()
            while True:
                self._print_main_menu()
                choice = input("请选择功能: ").strip().lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice in ("c", "config"):
                    self.system_config()
                else:
                    print("输入无效，请输入 1-5 之间的数字。")
        except (KeyboardInterrupt, EOFError):
            print("\n系统已退出。")
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==========  Board Game Battle System  ==========")
        print("1. Start New Battle")
        print("2. Continue Battle")
        print("3. View Historical Data")
        print("4. Data Analysis Center")
        print("5. Exit System")
        print("(输入 c 进入系统配置 System Configuration)")

    # ---------- recovery ----------
    def _recover_moves(self, game):
        """Prefer the longer of the cached key moves and the real-time move log."""
        stored = [m for m in (game["key_moves"] or "").split(",") if m]
        logged = self.db.get_move_logs(game["battle_id"])
        if len(logged) > len(stored):
            self.db.save_progress(game["battle_id"], logged)
            return logged
        return stored

    def _recover_unfinished(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            return
        for game in unfinished:
            self._recover_moves(game)
        ids = ", ".join(str(g["battle_id"]) for g in unfinished)
        print(f"检测到 {len(unfinished)} 个未完成对局（编号: {ids}），已完成数据恢复。"
              " 可通过 Continue Battle 继续。")

    # ---------- helpers ----------
    def _ask_choice(self, valid):
        while True:
            text = input("请输入选项: ").strip()
            if text in valid:
                return text
            print(f"输入无效，请输入 {'/'.join(valid)} 中的一个。")

    def _player_from_id(self, player_id):
        player = self.players.get_player(player_id)
        if player is None:
            player = Player(player_id, self.db.get_player_name(player_id))
        return player

    def _choose_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n--- 选择 {label} ---")
            if players:
                for p in players:
                    print(f"  ID {p.player_id}: {p.name}")
            else:
                print("  (暂无玩家档案)")
            print("  输入 ID 选择玩家 | n 新建玩家 | 0 返回")
            text = input("> ").strip().lower()
            if text == "0":
                return None
            if text == "n":
                name = input("请输入新玩家名称(1-12字符): ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空或超过12个字符）。")
                    continue
                print(f"已创建玩家 {player.name} (ID {player.player_id})")
                return player
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("未找到该玩家ID。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同。")
                    continue
                return player
            print("输入无效，请输入玩家ID、n 或 0。")

    def _report_result(self, game):
        if game.finished:
            if game.winner_index is None:
                print("对局结束：和棋。")
            else:
                print(f"对局结束：胜者 {game.players[game.winner_index].name}。")
        elif game.suspended:
            print("对局已暂存，可在 Continue Battle 中继续。")

    # ---------- battle ----------
    def start_new_battle(self):
        print("\n选择游戏类型: 1. 五子棋 Gomoku   2. 中国象棋 Xiangqi   0. 返回")
        choice = self._ask_choice(["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        p1 = self._choose_player("玩家1（黑方 / 红方先手）")
        if p1 is None:
            return
        p2 = self._choose_player("玩家2（白方 / 黑方）", exclude_id=p1.player_id)
        if p2 is None:
            return
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        game.run()
        self._report_result(game)

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        print("\n--- 未完成对局 ---")
        for g in unfinished:
            p1 = self.db.get_player_name(g["player1_id"])
            p2 = self.db.get_player_name(g["player2_id"])
            print(f"编号 {g['battle_id']} | {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{p1} vs {p2} | 已走 {g['total_moves']} 手 | 开始于 {_time_text(g['start_time'])}")
        ids = {g["battle_id"]: g for g in unfinished}
        print("输入对局编号继续，0 返回")
        while True:
            text = input("> ").strip()
            if text == "0":
                return
            if text.isdigit() and int(text) in ids:
                game_row = ids[int(text)]
                break
            print("输入无效，请输入列表中的对局编号或 0。")

        moves = self._recover_moves(game_row)
        p1 = self._player_from_id(game_row["player1_id"])
        p2 = self._player_from_id(game_row["player2_id"])
        game = GAME_CLASSES[game_row["game_type"]](p1, p2, self.db, self.config)
        game.resume(game_row["battle_id"], moves, game_row["start_time"])
        print(f"已恢复对局 {game_row['battle_id']}，共 {len(moves)} 手。")
        game.run()
        self._report_result(game)

    # ---------- history ----------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n--- 历史对局 ---")
        print("编号 | 类型 | 玩家1 | 玩家2 | 开始时间 | 手数 | 状态 | 胜者")
        for g in games:
            winner = self.db.get_player_name(g["winner_id"]) if g["winner_id"] else "-"
            print(f"{g['battle_id']} | {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{self.db.get_player_name(g['player1_id'])} | "
                  f"{self.db.get_player_name(g['player2_id'])} | {_time_text(g['start_time'])} | "
                  f"{g['total_moves']} | {'已结束' if g['status'] == 'finished' else '进行中'} | {winner}")
        print("输入对局编号查看走法详情，0 返回")
        text = input("> ").strip()
        if not text.isdigit() or text == "0":
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("未找到该对局。")
            return
        moves = [m for m in game["key_moves"].split(",") if m]
        print(f"\n对局 {game['battle_id']} 走法（共 {len(moves)} 手）:")
        for i in range(0, len(moves), 10):
            chunk = moves[i:i + 10]
            print("  " + "  ".join(f"{i + j + 1}.{m}" for j, m in enumerate(chunk)))
        for log in self.db.get_operation_logs(game["battle_id"]):
            print(f"  [{_time_text(log['op_time'])}] {log['content']}")

    # ---------- analysis ----------
    def analysis_center(self):
        while True:
            print("\n========== Data Analysis Center ==========")
            print("1. 7日对局活跃度排名 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局热力图与走法模式 (Opening Heatmap & Sequence Patterns)")
            print("4. 导出分析报告 CSV (Export CSV)")
            print("0. 返回")
            choice = self._ask_choice(["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_report()

    def _ask_game_type(self, allow_all=False):
        options = ["0", "1", "2"] if allow_all else ["1", "2"]
        print("选择游戏类型: 1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        choice = self._ask_choice(options)
        if choice == "0":
            return None
        return "gomoku" if choice == "1" else "xiangqi"

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("\n--- 7日对局频率排名（滑动窗口） ---")
        if not ranking:
            print("最近 7 天没有对局数据。")
            return
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>2}. {name}: {count} 局")

    def _show_win_rate(self):
        text = input("请输入玩家ID: ").strip()
        if not text.isdigit() or self.players.get_player(int(text)) is None:
            print("未找到该玩家ID。")
            return
        pid = int(text)
        game_type = self._ask_game_type(allow_all=True)
        print(f"胜率: {self.analytics.get_win_rate(pid, game_type) * 100:.1f}%")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_by_period(pid, period, game_type)
            print(f"-- 按{'周' if period == 'weekly' else '月'}统计 --")
            if not stats:
                print("  暂无数据")
            for key, rate in stats.items():
                print(f"  {key}: {rate * 100:.1f}%")
        print("-- 按对手等级统计 --")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            print(f"  {level}: {rate * 100:.1f}%")

    def _show_heatmap(self):
        game_type = self._ask_game_type()
        grid = self.analytics.get_opening_heatmap(game_type)
        print(f"\n--- {GAME_NAMES[game_type]} 开局热力图 ---")
        print(self.analytics.render_heatmap(grid, game_type))
        print("\n--- 高频走法序列（支持度 >= 2 局） ---")
        for length in (2, 3):
            patterns = self.analytics.mine_sequence_patterns(game_type, length, 2, 10)
            if not patterns:
                print(f"  长度 {length}: 暂无满足条件的模式")
            for pattern, support in patterns:
                print(f"  长度{length}: {' -> '.join(pattern)}  (支持度 {support})")

    def _export_report(self):
        game_type = self._ask_game_type()
        default_path = os.path.join(DATA_DIR, "analysis_report.csv")
        path = input(f"导出路径 (回车默认 {default_path}): ").strip() or default_path
        try:
            self.analytics.export_csv(path, game_type=game_type)
            print(f"分析报告已导出到: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ---------- system configuration ----------
    def system_config(self):
        while True:
            print("\n========== 系统配置 System Configuration ==========")
            print("1. 玩家管理 (Player Management)")
            print("2. 棋盘显示样式 (Board Style)")
            print("3. 清空所有数据 (Clear All Data)")
            print("0. 返回")
            choice = self._ask_choice(["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_board_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家档案 ---")
            if not players:
                print("  (暂无玩家)")
            for p in players:
                print(f"  ID {p.player_id}: {p.name}")
            print("输入 a 新建玩家 | d 删除玩家 | 0 返回")
            text = input("> ").strip().lower()
            if text == "0":
                return
            if text == "a":
                name = input("玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空或超过12个字符）。")
                else:
                    print(f"已创建玩家 {player.name} (ID {player.player_id})")
            elif text == "d":
                pid = input("请输入要删除的玩家ID: ").strip()
                if pid.isdigit() and self.players.delete_player(int(pid)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")
            else:
                print("输入无效。")

    def _set_board_style(self):
        current = self.config.get_board_style()
        print(f"当前显示样式: {STYLE_NAMES.get(current, current)}")
        print("1. compact 紧凑   2. standard 标准   3. expanded 展开   0. 返回")
        choice = self._ask_choice(["0", "1", "2", "3"])
        if choice == "0":
            return
        style = STYLE_CHOICES[choice]
        self.config.set_board_style(style)
        print(f"棋盘显示样式已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = input("该操作将清空所有对局、玩家和设置数据且不可恢复。输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
