"""Game lobby: main menu, battle management, history viewing, analysis and system settings."""

import datetime
import time

from data.analytics import AnalyticsCenter, GAME_TYPE_LABELS, LEVEL_LABELS
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame


def format_timestamp(timestamp):
    if timestamp is None:
        return "-"
    return datetime.datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Command line lobby that drives every module of the system."""

    MENU_OPTIONS = (
        "Start New Battle（开始新对局）",
        "Continue Battle（继续对局）",
        "View Historical Data（查看历史数据）",
        "Data Analysis Center（数据分析中心）",
        "Exit System（退出系统）",
    )

    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.input = input_func
        self.output = output_func

    # ------------------------------------------------------------------
    # Basic I/O helpers
    # ------------------------------------------------------------------
    def _say(self, text):
        self.output(text)

    def _ask(self, prompt):
        return (self.input(prompt) or "").strip()

    def _ask_index(self, prompt, upper):
        """Ask for an integer in [0, upper]; repeats until valid."""
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and 0 <= int(raw) <= upper:
                return int(raw)
            self._say(f"输入无效，请输入 0-{upper} 之间的数字。")

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else str(player_id)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        try:
            self._show_startup_notice()
            while True:
                self._show_menu()
                raw = self._ask("请选择功能编号 (1-5): ")
                if not raw.isdigit() or int(raw) not in range(1, 6):
                    self._say("输入无效，请输入 1-5 之间的数字。")
                    continue
                option = int(raw)
                if option == 5:
                    self._say("感谢使用，系统已退出。")
                    break
                handlers = {
                    1: self.start_new_battle,
                    2: self.continue_battle,
                    3: self.view_history,
                    4: self.analysis_center,
                }
                handlers[option]()
        finally:
            self.config.set_last_exit_time(time.time())
            self.config.save()

    def _show_menu(self):
        lines = ["", "========== 棋类对战与数据统计系统 =========="]
        for index, option in enumerate(self.MENU_OPTIONS, 1):
            lines.append(f"{index}. {option}")
        lines.append("=" * 46)
        self._say("\n".join(lines))

    def _show_startup_notice(self):
        if self.config.last_exit_time:
            self._say(f"上次退出时间：{format_timestamp(self.config.last_exit_time)}")
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            self._say(
                f"检测到 {len(unfinished)} 场未完成的对局（上次退出时已自动记录），"
                "可在“继续对局”中恢复。"
            )

    # ------------------------------------------------------------------
    # Game construction and play
    # ------------------------------------------------------------------
    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"unsupported game type: {game_type}")

    def _play(self, game):
        winner = game.run(input_func=self.input, output_func=self._say)
        if winner is not None:
            self._say(f"本局胜者：{winner.name}")
        return winner

    def _choose_game_type(self):
        self._say("请选择游戏类型：\n1. 五子棋\n2. 中国象棋\n0. 返回")
        index = self._ask_index("请输入编号: ", 2)
        if index == 1:
            return "gomoku"
        if index == 2:
            return "xiangqi"
        return None

    def _choose_player(self, label, exclude=None):
        while True:
            players = self.players.list_players()
            count = len(players)
            lines = [f"请选择{label}："]
            for index, player in enumerate(players, 1):
                lines.append(f"{index}. {player.name} (ID: {player.player_id})")
            lines.append(f"{count + 1}. 新建玩家")
            lines.append(f"{count + 2}. 系统设置（玩家管理 / 棋盘风格 / 清空数据）")
            lines.append("0. 返回")
            self._say("\n".join(lines))
            index = self._ask_index("请输入编号: ", count + 2)
            if index == 0:
                return None
            if index <= count:
                player = players[index - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    self._say("该玩家已被选为对手，请选择其他玩家。")
                    continue
                return player
            if index == count + 1:
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、超过20个字符或已存在。")
                    continue
                self._say(f"玩家 {player.name} 创建成功（ID: {player.player_id}）")
                return player
            self.system_config_menu()

    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._choose_player("玩家一（五子棋黑方 / 象棋红方先手）")
        if player1 is None:
            return
        player2 = self._choose_player("玩家二", exclude=player1)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        self._say(f"开始新对局：{GAME_TYPE_LABELS[game_type]}")
        self._play(game)

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            self._say("没有可恢复的未完成对局。")
            return
        lines = ["未完成的对局："]
        for index, row in enumerate(rows, 1):
            lines.append(
                f"{index}. [{GAME_TYPE_LABELS.get(row['game_type'], row['game_type'])}] "
                f"对局#{row['game_id']}  {self._player_name(row['player1_id'])} vs "
                f"{self._player_name(row['player2_id'])}  步数: {row['total_moves']}  "
                f"开始: {format_timestamp(row['start_time'])}"
            )
        lines.append("0. 返回")
        self._say("\n".join(lines))
        index = self._ask_index("请选择要恢复的对局编号: ", len(rows))
        if index == 0:
            return
        row = rows[index - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            self._say("该对局的玩家数据已不存在，无法恢复。")
            return
        game = self._build_game(row["game_type"], player1, player2)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        notations = row["move_sequence"].split() if row["move_sequence"] else []
        if not game.load_notations(notations):
            self._say("对局数据损坏，无法恢复。")
            return
        self._say(f"已从最近保存的状态恢复对局（共 {game.move_count()} 步）。")
        self._play(game)

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            self._say("暂无历史对局记录。")
            return
        lines = ["历史对局记录："]
        for row in rows:
            if row["status"] != "finished":
                outcome = "进行中/未完成"
            elif row["victory_result"] == "draw":
                outcome = "和棋"
            else:
                outcome = f"{self._player_name(row['winner_id'])} 获胜"
            lines.append(
                f"[#{row['game_id']}] {GAME_TYPE_LABELS.get(row['game_type'], row['game_type'])} | "
                f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])} | "
                f"开始: {format_timestamp(row['start_time'])} | "
                f"结束: {format_timestamp(row['end_time'])} | "
                f"步数: {row['total_moves']} | 结果: {outcome} | 状态: {row['status']}"
            )
            if row["move_sequence"]:
                lines.append(f"    关键走法: {row['move_sequence']}")
        self._say("\n".join(lines))

    # ------------------------------------------------------------------
    # Data analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            self._say(
                "数据分析中心:\n"
                "1. 7日对战频次排行（滑动窗口）\n"
                "2. 胜率统计（游戏类型 / 时间段 / 对手等级）\n"
                "3. 开局热力图与高频走法序列\n"
                "4. 导出分析结果为CSV\n"
                "0. 返回"
            )
            index = self._ask_index("请输入编号: ", 4)
            if index == 0:
                return
            if index == 1:
                self._show_ranking()
            elif index == 2:
                self._show_win_rates()
            elif index == 3:
                self._show_heatmap()
            elif index == 4:
                self._export_analysis()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._say("近7日内暂无对战记录。")
            return
        lines = ["近7日对战频次排行："]
        for index, (name, count) in enumerate(ranking, 1):
            lines.append(f"{index}. {name}: {count} 场")
        self._say("\n".join(lines))

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家数据。")
            return
        lines = ["玩家胜率："]
        for player in players:
            overall = self.analytics.get_win_rate(player.player_id)
            gomoku = self.analytics.get_win_rate(player.player_id, "gomoku")
            xiangqi = self.analytics.get_win_rate(player.player_id, "xiangqi")
            lines.append(
                f"{player.name}: 总胜率 {overall:.1%}  五子棋 {gomoku:.1%}  中国象棋 {xiangqi:.1%}"
            )
        self._say("\n".join(lines))

        self._say("时间段统计方式：1. 按周  2. 按月  0. 跳过")
        index = self._ask_index("请输入编号: ", 2)
        if index == 0:
            return
        period = "weekly" if index == 1 else "monthly"
        stats = self.analytics.get_win_rate_statistics(period=period)
        if not stats:
            self._say("暂无已完成对局的统计数据。")
            return
        lines = [f"按{'周' if period == 'weekly' else '月'}统计："]
        for stat in stats:
            lines.append(
                f"{stat.period} | {GAME_TYPE_LABELS.get(stat.game_type, stat.game_type)} | "
                f"{stat.player_name} | 对手等级: {LEVEL_LABELS.get(stat.opponent_level, stat.opponent_level)} | "
                f"胜率 {stat.win_rate:.1%}"
            )
        self._say("\n".join(lines))

    def _choose_analysis_game_type(self):
        self._say("请选择游戏类型：\n1. 五子棋\n2. 中国象棋\n0. 返回")
        index = self._ask_index("请输入编号: ", 2)
        if index == 1:
            return "gomoku"
        if index == 2:
            return "xiangqi"
        return None

    def _show_heatmap(self):
        game_type = self._choose_analysis_game_type()
        if game_type is None:
            return
        heatmap = self.analytics.get_opening_heatmap(game_type)
        self._say(heatmap.ascii_grid)
        patterns = self.analytics.get_move_sequence_patterns(game_type)
        if not patterns:
            self._say("暂无足够的高频走法序列数据。")
            return
        lines = ["高频开局走法序列（序列, 出现对局数）："]
        for pattern in patterns:
            lines.append(f"{pattern.sequence} : {pattern.support}")
        self._say("\n".join(lines))

    def _export_analysis(self):
        self._say("导出内容：\n1. 7日对战频次排行\n2. 胜率统计\n3. 高频开局走法序列\n0. 返回")
        index = self._ask_index("请输入编号: ", 3)
        if index == 0:
            return
        try:
            if index == 1:
                path = self._ask("导出文件路径（默认 exports/activity_ranking.csv）: ") or \
                    "exports/activity_ranking.csv"
                result = self.analytics.export_activity_ranking(path, 7)
            elif index == 2:
                path = self._ask("导出文件路径（默认 exports/win_rate.csv）: ") or \
                    "exports/win_rate.csv"
                result = self.analytics.export_win_rate_statistics(path)
            else:
                game_type = self._choose_analysis_game_type()
                if game_type is None:
                    return
                path = self._ask(
                    f"导出文件路径（默认 exports/{game_type}_sequences.csv）: "
                ) or f"exports/{game_type}_sequences.csv"
                result = self.analytics.export_move_sequence_patterns(path, game_type)
        except OSError as error:
            self._say(f"导出失败：{error}")
            return
        self._say(f"已导出 CSV 文件：{result.file_path}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config_menu(self):
        while True:
            self._say(
                "系统设置:\n"
                f"1. 切换棋盘显示风格（当前: {self.config.get_board_style()}）\n"
                "2. 创建玩家\n"
                "3. 删除玩家\n"
                "4. 清空所有系统数据（恢复默认状态）\n"
                "0. 返回"
            )
            index = self._ask_index("请输入编号: ", 4)
            if index == 0:
                self.config.save()
                return
            if index == 1:
                style = self._ask("请输入显示风格 (compact / standard / expanded): ")
                if self.config.set_board_style(style):
                    self.config.save()
                    self._say(f"棋盘显示风格已切换为 {style}")
                else:
                    self._say("风格无效，请输入 compact、standard 或 expanded。")
            elif index == 2:
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、超过20个字符或已存在。")
                else:
                    self._say(f"玩家 {player.name} 创建成功（ID: {player.player_id}）")
            elif index == 3:
                self._delete_player_menu()
            else:
                confirm = self._ask("此操作将清空全部对局与玩家数据，输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_defaults()
                    self.config.save()
                    self._say("系统数据已清空，已恢复默认状态。")
                else:
                    self._say("已取消清空操作。")

    def _delete_player_menu(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家可删除。")
            return
        lines = ["请选择要删除的玩家："]
        for index, player in enumerate(players, 1):
            lines.append(f"{index}. {player.name} (ID: {player.player_id})")
        lines.append("0. 取消")
        self._say("\n".join(lines))
        index = self._ask_index("请输入编号: ", len(players))
        if index == 0:
            return
        player = players[index - 1]
        if self.players.delete_player(player.player_id):
            self._say(f"玩家 {player.name} 已删除。")
        else:
            self._say("删除失败。")
