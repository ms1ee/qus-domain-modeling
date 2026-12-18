"""Main lobby: startup recovery notice, main menu and battle entry points."""
from data.analytics import AnalyticsCenter
from data.database import DatabaseManager, split_moves
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from ui import views
from ui.common import ExitRequest, choose_player, confirm, read_input
from utils.config import ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}

MAIN_MENU = """
==========  棋类对战与数据统计系统  ==========
  1. 开始新对局
  2. 继续对局
  3. 查看历史数据
  4. 数据分析中心
  5. 退出系统
  (输入 S 进入系统配置)
============================================"""


class Lobby:
    """Application controller wiring the database, managers and menus together."""

    def __init__(self, config=None, db=None):
        self.config = config or ConfigManager()
        self.db = db or DatabaseManager(self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    def run(self):
        try:
            self._recovery_notice()
            while True:
                print(MAIN_MENU)
                choice = read_input("请输入功能编号: ")
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    views.show_history(self)
                elif choice == "4":
                    views.analysis_center(self)
                elif choice.lower() == "s":
                    views.system_config(self)
                elif choice == "5":
                    if confirm("确认退出系统？(y/n): "):
                        print("感谢使用，再见！")
                        break
                else:
                    print("输入无效，请输入菜单中的数字编号（1-5）。")
        except ExitRequest:
            print("\n输入结束，系统已退出。")
        finally:
            self.db.close()

    def _recovery_notice(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局（可能因异常退出产生，"
                  f"已恢复至最近的缓存步）。可选择“继续对局”恢复。")

    # ---------------------------------------------------------- battles
    def start_new_battle(self):
        print("请选择棋种: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = read_input("请输入编号: ")
        if choice == "0":
            return
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(choice)
        if game_type is None:
            print("输入无效，请输入 0、1 或 2。")
            return
        black_or_red = choose_player(self, "请选择黑方/红方(先手)选手")
        if black_or_red is None:
            return
        white_or_black = choose_player(
            self, "请选择白方/黑方(后手)选手", exclude_id=black_or_red.player_id
        )
        if white_or_black is None:
            return
        game = GAME_CLASSES[game_type](black_or_red, white_or_black, self.db, self.config)
        game.start_new()
        self._play(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("未完成的对局：")
        names = {p.player_id: p.name for p in self.players.list_players()}
        for index, record in enumerate(unfinished, 1):
            cached = len(split_moves(record["move_sequence"]))
            print(f"  {index}. 编号#{record['game_id']} {GAME_NAMES.get(record['game_type'], '')} "
                  f"{names.get(record['player1_id'], '已删除')} vs "
                  f"{names.get(record['player2_id'], '已删除')} | 已缓存 {cached} 步")
        raw = read_input("请选择要继续的对局序号（0 返回）: ")
        if raw == "0":
            return
        if not raw.isdigit() or not 1 <= int(raw) <= len(unfinished):
            print("输入无效，请输入列表中的序号。")
            return
        record = unfinished[int(raw) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的选手已被删除，无法继续。")
            return
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(record["game_id"], record["start_time"], split_moves(record["move_sequence"]))
        except ValueError as exc:
            print(f"对局恢复失败: {exc}")
            return
        self._play(game)

    def _play(self, game):
        result = game.run()
        if result == "suspended":
            print("已返回主菜单。")
