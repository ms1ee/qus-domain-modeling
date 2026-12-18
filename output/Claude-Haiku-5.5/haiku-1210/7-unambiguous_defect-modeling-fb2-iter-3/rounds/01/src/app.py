"""Application shell: main lobby menu, battle management, history, analysis and system configuration."""

import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import (
    ConfigManager,
    DB_PATH,
    ANALYSIS_EXPORT_PATH,
    DISPLAY_STYLES,
    DISPLAY_STYLE_LABELS,
)


GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


class ExitRequested(Exception):
    """Raised when the input stream ends and the system must shut down."""


class Application:
    MAIN_MENU = [
        "开始新对局",
        "继续对局",
        "查看历史数据",
        "数据分析中心",
        "退出系统",
    ]

    def __init__(self, db_path=DB_PATH, input_func=input, output_func=print):
        self.input_func = input_func
        self.output_func = output_func
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ------------------------------------------------------------------ helpers
    def _say(self, message=""):
        self.output_func(message)

    def _ask(self, prompt):
        try:
            return self.input_func(prompt).strip()
        except EOFError:
            raise ExitRequested()

    def _shutdown(self):
        try:
            self.config.set_last_exit_time(int(time.time()))
        finally:
            self.db.close()

    @staticmethod
    def _fmt_time(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))

    # --------------------------------------------------------------- lifecycle
    def run(self):
        self._say("欢迎使用棋类对战与数据统计系统。")
        self._notify_unfinished()
        try:
            while self.running:
                self._main_menu()
        except ExitRequested:
            self._say("\n检测到输入结束，系统正在退出...")
        finally:
            self._shutdown()
        self._say("已退出系统，再见！")

    def _notify_unfinished(self):
        record = self.db.get_unfinished_game()
        if record:
            self._say(
                f"检测到未完成的对局（编号 {record['game_id']}，"
                f"已记录 {record['total_moves']} 手），可选择【继续对局】恢复。"
            )

    # -------------------------------------------------------------- main menu
    def _main_menu(self):
        self._say("\n===== 棋类对战与数据统计系统 =====")
        for index, label in enumerate(self.MAIN_MENU, start=1):
            self._say(f"{index}. {label}")
        self._say("提示：输入 c 可进入系统配置（玩家管理 / 显示风格 / 清空数据）")
        choice = self._ask("请输入功能编号 (1-5): ")

        if choice.lower() == "c":
            self._system_config_menu()
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(self.MAIN_MENU):
            self._say("输入错误：请输入 1 到 5 之间的数字。")
            return

        selection = int(choice)
        if selection == 1:
            self._start_new_battle()
        elif selection == 2:
            self._continue_battle()
        elif selection == 3:
            self._view_history()
        elif selection == 4:
            self._data_analysis_menu()
        else:
            self.running = False

    # ---------------------------------------------------------------- battles
    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"未知的游戏类型: {game_type}")

    def _start_new_battle(self):
        self._say("\n请选择游戏类型：")
        self._say("1. 五子棋")
        self._say("2. 中国象棋")
        self._say("0. 返回")
        choice = self._ask("请输入编号: ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            self._say("输入错误：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"

        player1 = self._select_player("玩家一")
        if player1 is None:
            return
        player2 = self._select_player("玩家二")
        if player2 is None:
            return
        if player1.player_id == player2.player_id:
            self._say("两名玩家不能相同，请重新开始。")
            return

        game = self._build_game(game_type, player1, player2)
        game.run(self.input_func, self.output_func)
        if game.finished:
            self._say("对局已结束并已写入历史数据。")

    def _continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            self._say("没有未完成的对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._say("对局玩家信息缺失，无法恢复该对局。")
            return

        game = self._build_game(record["game_type"], player1, player2)
        tokens = record["move_sequence"].split()
        try:
            game.resume(record["game_id"], record["start_time"], tokens)
        except ValueError as error:
            self._say(f"恢复失败：{error}")
            return
        self._say(f"已恢复对局 #{record['game_id']}，共 {len(tokens)} 手。")
        game.run(self.input_func, self.output_func)
        if game.finished:
            self._say("对局已结束并已写入历史数据。")

    def _select_player(self, label):
        while True:
            players = self.players.list_players()
            if players:
                self._say(f"\n当前玩家列表（{label}）：")
                for player in players:
                    self._say(f"  {player.player_id}  {player.name}")
            else:
                self._say("暂无玩家，请先新建玩家。")
            text = self._ask(f"请选择{label}的玩家ID（n 新建玩家，0 取消）: ")
            if text == "0":
                return None
            if text.lower() == "n":
                created = self._create_player_interactive()
                if created is not None:
                    return created
                continue
            player = self.players.get_player(text.upper())
            if player is not None:
                return player
            self._say("未找到该玩家ID，请重新输入。")

    def _create_player_interactive(self):
        name = self._ask("请输入玩家名称: ")
        player = self.players.create_player(name)
        if player is None:
            self._say("创建失败：名称为空或超过长度限制，或玩家数量已达上限。")
            return None
        self._say(f"玩家创建成功：{player.player_id} {player.name}")
        return player

    # ---------------------------------------------------------------- history
    def _view_history(self):
        games = self.db.list_games(ascending=False)
        if not games:
            self._say("暂无历史对局记录。")
            return
        names = {row["player_id"]: row["name"] for row in self.db.list_player_rows()}
        self._say("\n编号  类型      对局双方                 开始时间             手数  状态      结果")
        self._say("-" * 96)
        for game in games:
            p1 = names.get(game["player1_id"], game["player1_id"])
            p2 = names.get(game["player2_id"], game["player2_id"])
            if game["status"] == "finished":
                if game["winner_id"] is None:
                    result = "和棋"
                else:
                    result = f"胜者 {names.get(game['winner_id'], game['winner_id'])}"
            else:
                result = "未完成"
            status = "已结束" if game["status"] == "finished" else "进行中"
            self._say(
                f"{game['game_id']:<6}{GAME_TYPE_LABELS.get(game['game_type'], game['game_type']):<10}"
                f"{(p1 + ' vs ' + p2):<25}{self._fmt_time(game['start_time']):<21}"
                f"{game['total_moves']:<6}{status:<10}{result}"
            )

    # -------------------------------------------------------------- analysis
    def _data_analysis_menu(self):
        while True:
            self._say("\n===== 数据分析中心 =====")
            self._say("1. 玩家近7日对局频次排行")
            self._say("2. 胜率统计")
            self._say("3. 开局热力图与高频走法序列")
            self._say("4. 导出分析结果为 CSV")
            self._say("0. 返回主菜单")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_analysis()
            else:
                self._say("输入错误：请输入 0 到 4 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("近7日无对局记录。")
            return
        self._say("\n排名  玩家            近7日对局数")
        for index, (name, count) in enumerate(ranking, start=1):
            self._say(f"{index:<6}{name:<16}{count}")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家数据。")
            return
        self._say("\n玩家ID  玩家名称         全部胜率   五子棋胜率  中国象棋胜率")
        for player in players:
            overall = self.analytics.get_win_rate(player.player_id)
            gomoku = self.analytics.get_win_rate(player.player_id, "gomoku")
            xiangqi = self.analytics.get_win_rate(player.player_id, "xiangqi")
            self._say(
                f"{player.player_id:<9}{player.name:<17}{overall:<11.2%}"
                f"{gomoku:<12.2%}{xiangqi:.2%}"
            )
        period = self._ask("按周(weekly)或按月(monthly)统计分组胜率，回车跳过: ").lower()
        if period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_statistics(period=period)
            if not stats:
                self._say("暂无已结束对局的分组统计数据。")
                return
            self._say("\n游戏类型    周期         对手等级      胜率     参与次数")
            for item in stats:
                self._say(
                    f"{GAME_TYPE_LABELS.get(item.game_type, item.game_type):<12}"
                    f"{item.period:<13}{item.opponent_level:<14}"
                    f"{item.win_rate:<9.2%}{item.games}"
                )

    def _show_opening_analysis(self):
        heatmap = self.analytics.get_opening_heatmap()
        self._say("\n五子棋开局热力图（前10手）：")
        self._say(heatmap.ascii_output)
        patterns = self.analytics.get_frequent_sequences()
        if not patterns:
            self._say("暂无满足最小支持度的高频走法序列。")
            return
        self._say("\n高频走法序列（Top 10）：")
        self._say("支持度  序列")
        for pattern in patterns[:10]:
            self._say(f"{pattern.support:<8}{pattern.sequence}")

    def _export_analysis(self):
        path = self._ask(f"导出路径（回车使用默认 {ANALYSIS_EXPORT_PATH}）: ")
        if not path:
            path = ANALYSIS_EXPORT_PATH
        try:
            exported = self.analytics.export_csv(path)
        except OSError as error:
            self._say(f"导出失败：{error}")
            return
        self._say(f"分析结果已导出到：{exported}")

    # ----------------------------------------------------------- system config
    def _system_config_menu(self):
        while True:
            self._say("\n===== 系统配置 =====")
            self._say("1. 新建玩家")
            self._say("2. 删除玩家")
            self._say("3. 查看玩家列表")
            self._say("4. 切换棋盘显示风格")
            self._say("5. 清空所有系统数据（恢复默认状态）")
            self._say("0. 返回主菜单")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                self._delete_player_interactive()
            elif choice == "3":
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                for player in players:
                    self._say(f"{player.player_id}  {player.name}")
            elif choice == "4":
                self._change_display_style()
            elif choice == "5":
                self._clear_all_data()
            else:
                self._say("输入错误：请输入 0 到 5 之间的数字。")

    def _delete_player_interactive(self):
        player_id = self._ask("请输入要删除的玩家ID: ").upper()
        if not player_id:
            self._say("玩家ID不能为空。")
            return
        if self.players.delete_player(player_id):
            self._say(f"玩家 {player_id} 已删除。")
        else:
            self._say("删除失败：未找到该玩家。")

    def _change_display_style(self):
        self._say("\n请选择棋盘显示风格：")
        styles = list(DISPLAY_STYLES)
        for index, style in enumerate(styles, start=1):
            self._say(f"{index}. {DISPLAY_STYLE_LABELS[style]} ({style})")
        choice = self._ask("请输入编号: ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(styles):
            self._say("输入错误：请输入有效编号。")
            return
        style = styles[int(choice) - 1]
        if self.config.set_display_style(style):
            self._say(f"棋盘显示风格已切换为：{DISPLAY_STYLE_LABELS[style]}")
        else:
            self._say("切换失败：不支持的显示风格。")

    def _clear_all_data(self):
        confirm = self._ask("此操作将删除全部对局、玩家与分析数据，输入 YES 确认: ")
        if confirm != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self._say("系统数据已清空，已恢复默认状态。")
