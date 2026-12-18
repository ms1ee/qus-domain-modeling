"""Main application: lobby menu, battle management and history viewing."""
import time

from app.analysis_view import AnalysisMenu
from app.settings import SettingsMenu
from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

DEFAULT_DB_PATH = "boardgame.db"
DEFAULT_CONFIG_PATH = "boardgame_config.json"
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}

MAIN_MENU = """
==============================
        棋类对战系统
==============================
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
(输入 c 进入系统配置)
------------------------------"""


def format_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=DEFAULT_CONFIG_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._closed = False

    def run(self):
        try:
            self._report_unfinished()
            while True:
                print(MAIN_MENU)
                choice = input("请输入功能编号: ").strip().lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    AnalysisMenu(self).run()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice == "c":
                    SettingsMenu(self).run()
                else:
                    print("输入错误：请输入 1-5 之间的功能编号。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，未完成的对局已保存，下次可通过“继续对局”恢复。")
        finally:
            self.shutdown()

    def shutdown(self):
        if self._closed:
            return
        unfinished = len(self.db.list_games(status="ongoing"))
        self.db.set_state("last_exit_time", time.time())
        self.db.set_state("has_unfinished_battle", "1" if unfinished else "0")
        self.config.save()
        self.db.close()
        self._closed = True

    def _report_unfinished(self):
        unfinished = self.db.list_games(status="ongoing")
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可通过“继续对局”恢复。")

    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def choose_player(self, label, exclude=None):
        while True:
            players = self.players.list_players()
            print(f"\n可选玩家（{label}）:")
            if not players:
                print("  (暂无玩家，请先新建)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name}")
            print("  n. 新建玩家")
            choice = input("请输入编号选择玩家（n 新建）: ").strip().lower()
            if choice == "n":
                name = input("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("错误：玩家名称不能为空、不能超过20个字符且不能重复。")
                    continue
                print(f"已创建玩家：{player.name}")
            elif choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
            else:
                print("输入错误：请输入有效的玩家编号或 n。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                print("错误：两名玩家不能是同一人。")
                continue
            return player

    def start_new_battle(self):
        print("\n请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        game_cls = {"1": GomokuGame, "2": XiangqiGame}.get(choice)
        if game_cls is None:
            print("输入错误：请输入 0、1 或 2。")
            return
        player1 = self.choose_player("玩家一（先手）")
        player2 = self.choose_player("玩家二（后手）", exclude=player1)
        game = game_cls(player1, player2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        rows = self.db.list_games(status="ongoing")
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("\n未完成的对局:")
        for index, row in enumerate(rows, 1):
            print(f"  {index}. [ID {row['game_id']}] {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{names.get(row['player1_id'], '?')} VS {names.get(row['player2_id'], '?')} "
                  f"已走 {row['total_moves']} 步  开始于 {format_time(row['start_time'])}")
        choice = input("请选择要继续的对局编号（0 返回）: ").strip()
        if not choice.isdigit() or not (0 <= int(choice) <= len(rows)):
            print("输入错误：编号无效。")
            return
        if int(choice) == 0:
            return
        row = rows[int(choice) - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("错误：对局玩家数据缺失，无法恢复。")
            return
        game_cls = GAME_CLASSES.get(row["game_type"])
        if game_cls is None:
            print("错误：未知的对局类型，无法恢复。")
            return
        game = game_cls(player1, player2, self.db, self.config)
        game.attach_record(row["game_id"], row["start_time"])
        if not game.resume(row["move_sequence"]):
            print("对局数据恢复失败，已返回主菜单。")
            return
        print(f"已恢复对局 ID {row['game_id']}，共 {len(game.moves)} 步。")
        self._play(game)

    def _play(self, game):
        finished = game.run()
        if not finished:
            print("对局已暂停，已保存进度。")

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局数据。")
            return
        names = self._player_names()
        print("\n历史对局列表:")
        print(f"{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<19} "
              f"{'结束时间':<19} {'总步数':>5} {'胜者':<10} {'结果':<8} {'状态':<8} 关键走法")
        for row in rows:
            moves = (row["move_sequence"] or "").split()
            key_moves = " ".join(moves[:10]) + (" ..." if len(moves) > 10 else "")
            winner = names.get(row["winner_id"], "-") if row["winner_id"] else "-"
            print(f"{row['game_id']:>4} {GAME_TYPE_NAMES.get(row['game_type'], '-'):<8} "
                  f"{names.get(row['player1_id'], '?'):<10} {names.get(row['player2_id'], '?'):<10} "
                  f"{format_time(row['start_time']):<19} {format_time(row['end_time']):<19} "
                  f"{row['total_moves']:>5} {winner:<10} {row['victory_result'] or '-':<8} "
                  f"{row['status']:<8} {key_moves}")
        choice = input("输入对局 ID 查看详情（回车返回）: ").strip()
        if not choice:
            return
        if not choice.isdigit():
            print("输入错误：请输入数字 ID。")
            return
        row = self.db.get_game(int(choice))
        if row is None:
            print("未找到该对局。")
            return
        print(f"\n对局 ID {row['game_id']} 完整走法：")
        print(row["move_sequence"] or "(无)")
        print("操作日志：")
        for log in self.db.get_logs(row["game_id"]):
            print(f"  {format_time(log['timestamp'])} {log['operation_type']} {log['details']}")
