"""Command-line lobby: main menu, battles, configuration, history and analysis screens."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

MAIN_MENU_TEXT = (
    "\n========== 棋类对战与数据统计系统 ==========\n"
    "1. 开始新对局 (Start New Battle)\n"
    "2. 继续对局 (Continue Battle)\n"
    "3. 查看历史数据 (View Historical Data)\n"
    "4. 数据分析中心 (Data Analysis Center)\n"
    "5. 退出系统 (Exit System)"
)
NEW_BATTLE_MENU_TEXT = (
    "\n---------- 开始新对局 ----------\n"
    "1. 五子棋 (Gomoku)\n"
    "2. 中国象棋 (Chinese Chess)\n"
    "3. 玩家管理\n"
    "4. 棋盘显示样式\n"
    "5. 清空所有数据\n"
    "0. 返回"
)
ANALYSIS_MENU_TEXT = (
    "\n---------- 数据分析中心 ----------\n"
    "1. 近7日对局频次排行\n"
    "2. 胜率统计\n"
    "3. 开局热力图\n"
    "4. 高频走法序列挖掘\n"
    "5. 导出分析结果 (CSV)\n"
    "0. 返回"
)


class _ExitRequest(Exception):
    """Raised when the input stream ends while in the lobby."""


class GameLobby:
    def __init__(self, db_manager, config_manager, input_func=input, output=print):
        self.db = db_manager
        self.config = config_manager
        self.input_func = input_func
        self.output = output
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers -----------------------------------------------------
    def _ask(self, prompt=""):
        try:
            return self.input_func(prompt).strip()
        except EOFError:
            raise _ExitRequest()

    def _say(self, text=""):
        self.output(text)

    def _choose(self, prompt, options):
        while True:
            value = self._ask(prompt)
            if value in options:
                return value
            self._say(f"输入无效，请输入以下选项之一：{' / '.join(options)}")

    def _names(self):
        return {player.player_id: player.name for player in self.players.list_players()}

    @staticmethod
    def _format_time(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))

    # ----- main loop ---------------------------------------------------------
    def run(self):
        self._say("欢迎使用棋类对战与数据统计系统")
        self._check_recovery()
        self.config.update({"last_exit_clean": False})
        try:
            while True:
                self._say(MAIN_MENU_TEXT)
                choice = self._choose("请选择功能 [1-5]: ", ["1", "2", "3", "4", "5"])
                if choice == "1":
                    self._new_battle_menu()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                else:
                    break
        except _ExitRequest:
            pass
        self.config.update({"last_exit_clean": True})
        self._say("系统已退出，未完成的对局已保存。")

    def _check_recovery(self):
        if self.config.get("last_exit_clean", True):
            return
        ongoing = self.db.list_games(status="ongoing")
        if ongoing:
            self._say(f"检测到上次异常退出，已保留 {len(ongoing)} 场未完成对局的缓存进度。"
                      "可通过“继续对局”恢复。")

    # ----- start new battle --------------------------------------------------
    def _new_battle_menu(self):
        while True:
            self._say(NEW_BATTLE_MENU_TEXT)
            choice = self._choose("请选择 [0-5]: ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._start_battle("gomoku")
            elif choice == "2":
                self._start_battle("xiangqi")
            elif choice == "3":
                self._player_management()
            elif choice == "4":
                self._board_style_menu()
            else:
                self._clear_all_data()

    def _select_player(self, title):
        while True:
            players = self.players.list_players()
            self._say(title)
            for index, player in enumerate(players, 1):
                self._say(f"  {index}. {player.name} (ID {player.player_id})")
            self._say("  0. 新建玩家")
            options = ["0"] + [str(i) for i in range(1, len(players) + 1)]
            choice = self._choose("请输入编号: ", options)
            if choice == "0":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称不能为空、过长或已存在。")
                    continue
                self._say(f"已创建玩家 {player.name} (ID {player.player_id})")
                return player
            return players[int(choice) - 1]

    def _start_battle(self, game_type):
        player1 = self._select_player("选择玩家1（执黑/红方先行）")
        while True:
            player2 = self._select_player("选择玩家2")
            if player2.player_id != player1.player_id:
                break
            self._say("两名玩家不能相同，请重新选择。")
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start()
        self._say(f"对局开始：{GAME_NAMES[game_type]}  {player1.name} vs {player2.name} "
                  f"(对局ID {game.game_id})")
        self._play(game)

    def _play(self, game):
        status = game.run(self.input_func, self.output)
        if status == "suspended":
            self._say(f"对局 {game.game_id} 已保存为未完成状态，可通过“继续对局”恢复。")
        else:
            winner = game.winner.name if game.winner is not None else "平局"
            self._say(f"对局 {game.game_id} 结束：{game.result_reason}，胜者：{winner}")

    # ----- continue battle ---------------------------------------------------
    def _continue_battle(self):
        ongoing = self.db.list_games(status="ongoing")
        if not ongoing:
            self._say("没有未完成的对局。")
            return
        names = self._names()
        self._say("未完成的对局：")
        for index, record in enumerate(ongoing, 1):
            p1 = names.get(record["player1_id"], f"#{record['player1_id']}")
            p2 = names.get(record["player2_id"], f"#{record['player2_id']}")
            self._say(f"  {index}. 对局ID {record['game_id']} | {GAME_NAMES[record['game_type']]} | "
                      f"{p1} vs {p2} | 已走 {record['total_moves']} 步 | "
                      f"开始于 {self._format_time(record['start_time'])}")
        options = ["0"] + [str(i) for i in range(1, len(ongoing) + 1)]
        self._say("  0. 返回")
        choice = self._choose("请选择要继续的对局编号: ", options)
        if choice == "0":
            return
        record = ongoing[int(choice) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._say("对局玩家信息缺失，无法恢复。")
            return
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        moves = record["move_sequence"].split()
        try:
            game.resume(record["game_id"], record["start_time"], moves)
        except ValueError as exc:
            self._say(f"恢复失败：{exc}")
            return
        self._say(f"已恢复对局 {record['game_id']}，共 {len(moves)} 步。")
        self._play(game)

    # ----- history -----------------------------------------------------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            self._say("暂无历史对局记录。")
            return
        names = self._names()
        self._say("ID | 类型 | 玩家1 | 玩家2 | 开始时间 | 结束时间 | 步数 | 胜者 | 状态")
        for game in games:
            p1 = names.get(game["player1_id"], f"#{game['player1_id']}")
            p2 = names.get(game["player2_id"], f"#{game['player2_id']}")
            winner = names.get(game["winner_id"], "-") if game["winner_id"] else "-"
            self._say(f"{game['game_id']} | {GAME_NAMES[game['game_type']]} | {p1} | {p2} | "
                      f"{self._format_time(game['start_time'])} | {self._format_time(game['end_time'])} | "
                      f"{game['total_moves']} | {winner} | "
                      f"{'已结束' if game['status'] == 'finished' else '未完成'}")
        detail = self._ask("输入对局ID查看完整记录（回车返回）: ")
        if not detail:
            return
        if not detail.isdigit():
            self._say("对局ID必须为数字。")
            return
        match = [game for game in games if game["game_id"] == int(detail)]
        if not match:
            self._say("未找到该对局。")
            return
        game = match[0]
        self._say(f"对局ID: {game['game_id']}  类型: {GAME_NAMES[game['game_type']]}  "
                  f"状态: {game['status']}")
        self._say(f"开始: {self._format_time(game['start_time'])}  结束: {self._format_time(game['end_time'])}  "
                  f"时长: {game['duration'] if game['duration'] is not None else '-'} 秒")
        self._say(f"总步数: {game['total_moves']}  胜者ID: {game['winner_id']}")
        self._say("关键走法序列:")
        self._say(game["move_sequence"] or "(无)")

    # ----- configuration -----------------------------------------------------
    def _player_management(self):
        while True:
            self._say("\n---------- 玩家管理 ----------\n1. 查看玩家\n2. 新建玩家\n3. 删除玩家\n0. 返回")
            choice = self._choose("请选择 [0-3]: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                for player in players:
                    self._say(f"  ID {player.player_id}: {player.name}")
            elif choice == "2":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称不能为空、过长或已存在。")
                else:
                    self._say(f"已创建玩家 {player.name} (ID {player.player_id})")
            else:
                value = self._ask("请输入要删除的玩家ID: ")
                if not value.isdigit():
                    self._say("玩家ID必须为数字。")
                elif self.players.delete_player(int(value)):
                    self._say("玩家已删除。")
                else:
                    self._say("未找到该玩家。")

    def _board_style_menu(self):
        current = self.config.get_board_style()
        self._say(f"当前棋盘样式：{STYLE_NAMES[current]}")
        self._say("1. 紧凑 (compact)\n2. 标准 (standard)\n3. 扩展 (expanded)\n0. 返回")
        choice = self._choose("请选择 [0-3]: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        self._say(f"棋盘样式已切换为：{STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = self._ask("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if confirm != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self.config.clear_operation_log()
        self._say("所有数据已清空，系统已恢复默认状态。")

    # ----- analysis ----------------------------------------------------------
    def _choose_game_type(self, allow_all=False):
        if allow_all:
            self._say("1. 全部  2. 五子棋  3. 中国象棋")
            choice = self._choose("请选择类型 [1-3]: ", ["1", "2", "3"])
            return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]
        self._say("1. 五子棋  2. 中国象棋")
        choice = self._choose("请选择类型 [1-2]: ", ["1", "2"])
        return {"1": "gomoku", "2": "xiangqi"}[choice]

    def _analysis_center(self):
        while True:
            self._say(ANALYSIS_MENU_TEXT)
            choice = self._choose("请选择 [0-5]: ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                ranking = self.analytics.get_activity_ranking(7)
                self._say("近7日对局频次排行（滑动窗口）：")
                self._say("排名 | 玩家 | 对局数")
                for rank, (name, count) in enumerate(ranking, 1):
                    self._say(f"{rank} | {name} | {count}")
            elif choice == "2":
                self._win_rate_report()
            elif choice == "3":
                game_type = self._choose_game_type()
                grid = self.analytics.get_opening_heatmap(game_type)
                self._say(AnalyticsCenter.render_heatmap(game_type, grid))
            elif choice == "4":
                game_type = self._choose_game_type(allow_all=True)
                patterns = self.analytics.mine_frequent_sequences(game_type)
                if not patterns:
                    self._say("没有达到支持度阈值的高频走法序列。")
                for pattern, support in patterns:
                    self._say(f"{' -> '.join(pattern)}    支持度 {support}")
            else:
                game_type = self._choose_game_type()
                default_path = os.path.join(DATA_DIR, "analysis_export.csv")
                path = self._ask(f"导出路径（回车默认 {default_path}）: ") or default_path
                try:
                    self.analytics.export_csv(path, game_type)
                    self._say(f"分析结果已导出：{path}")
                except OSError as exc:
                    self._say(f"导出失败：{exc}")

    def _win_rate_report(self):
        player = self._select_player("选择要统计的玩家")
        game_type = self._choose_game_type(allow_all=True)
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        self._say(f"{player.name} 总胜率：{overall:.1%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        self._say("按周胜率：" + (", ".join(f"{k}: {v:.1%}" for k, v in weekly.items()) or "无数据"))
        self._say("按月胜率：" + (", ".join(f"{k}: {v:.1%}" for k, v in monthly.items()) or "无数据"))
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        labels = {"novice": "新手对手", "intermediate": "中级对手", "expert": "高手对手"}
        for level, rate in levels.items():
            self._say(f"对阵{labels[level]}胜率：{rate:.1%}")
