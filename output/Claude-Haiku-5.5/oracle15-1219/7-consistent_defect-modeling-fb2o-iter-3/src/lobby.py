"""Command line lobby: main menu, battle selection, history and analysis."""

import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager, MAX_NAME_LENGTH
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
EXPORT_DEFAULT = "data/analysis_export.csv"


class ExitRequested(Exception):
    """Raised when standard input is closed."""


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(
            db_manager, max_profiles=config_manager.get_max_player_profiles())
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers ------------------------------------------------------------
    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise ExitRequested()

    def _read_choice(self, prompt, valid_options):
        options = list(valid_options)
        while True:
            text = self._input(prompt)
            if text.isdigit() and int(text) in options:
                return int(text)
            print("输入无效，请输入列表中的数字编号。")

    @staticmethod
    def _fmt_time(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))

    def _player_names(self):
        return {p.player_id: p.name for p in self.player_manager.list_players()}

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, f"已删除玩家({player_id})")

    # ----- main loop -------------------------------------------------------------------
    def run(self):
        try:
            self._report_unfinished()
            while True:
                print("\n========== 棋类对战与数据统计系统 ==========")
                print("1. 开始新对局 (Start New Battle)")
                print("2. 继续对局 (Continue Battle)")
                print("3. 查看历史数据 (View Historical Data)")
                print("4. 数据分析中心 (Data Analysis Center)")
                print("5. 退出系统 (Exit System)")
                choice = self._read_choice("请选择功能编号 (1-5): ", range(1, 6))
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    print("感谢使用，系统已退出。")
                    return
        except (ExitRequested, KeyboardInterrupt):
            print("\n系统已退出，未完成的对局已自动保存。")

    def _report_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"检测到 {count} 场未完成对局（上次退出时已自动保存），可通过“继续对局”恢复。")

    # ----- new battle --------------------------------------------------------------------
    def start_new_battle(self):
        print("\n请选择游戏类型：")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回主菜单")
        choice = self._read_choice("请输入选项: ", range(0, 4))
        if choice == 0:
            return
        if choice == 3:
            self.system_settings()
            return
        game_class = GomokuGame if choice == 1 else XiangqiGame
        player1 = self.select_player("请选择玩家一（五子棋执黑先手 / 象棋执红先手）")
        if player1 is None:
            return
        player2 = self.select_player("请选择玩家二", exclude=player1.player_id)
        if player2 is None:
            return
        game = game_class(player1, player2, self.db, self.config)
        game.run()

    def select_player(self, title, exclude=None):
        while True:
            players = [p for p in self.player_manager.list_players()
                       if p.player_id != exclude]
            print(f"\n{title}")
            if not players:
                print("  (暂无玩家档案)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} [{player.player_id}]")
            print("  n. 新建玩家    d. 删除玩家    0. 返回")
            text = self._input("请输入选项: ").lower()
            if text == "0":
                return None
            if text == "n":
                created = self.create_player()
                if created is not None:
                    if created.player_id != exclude:
                        return created
                continue
            if text == "d":
                self.delete_player()
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                return players[int(text) - 1]
            print("输入无效，请重新选择。")

    def create_player(self):
        name = self._input(f"请输入新玩家名称（最多 {MAX_NAME_LENGTH} 个字符）: ")
        before = len(self.player_manager.list_players())
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称不能为空、不能超过限制长度，或名称已存在。")
            return None
        if before >= self.config.get_max_player_profiles():
            print("玩家档案已达上限，已自动移除最早创建的档案。")
        print(f"玩家 {player.name} 创建成功，ID: {player.player_id}")
        return player

    def delete_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("没有可删除的玩家档案。")
            return
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} [{player.player_id}]")
        choice = self._read_choice("请输入要删除的玩家编号 (0 取消): ", range(0, len(players) + 1))
        if choice == 0:
            return
        target = players[choice - 1]
        self.player_manager.delete_player(target.player_id)
        print(f"玩家 {target.name} 已删除（历史对局记录保留）。")

    # ----- continue battle ------------------------------------------------------------------
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        names = self._player_names()
        print("\n未完成对局：")
        for index, game in enumerate(unfinished, 1):
            print(f"  {index}. [ID {game['game_id']}] {GAME_NAMES.get(game['game_type'], game['game_type'])} "
                  f"{names.get(game['player1_id'], game['player1_id'])} vs "
                  f"{names.get(game['player2_id'], game['player2_id'])} "
                  f"已走 {game['total_moves']} 步 开始于 {self._fmt_time(game['start_time'])}")
        choice = self._read_choice("请选择要继续的对局编号 (0 返回): ", range(0, len(unfinished) + 1))
        if choice == 0:
            return
        record = unfinished[choice - 1]
        game_class = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game = game_class(player1, player2, self.db, self.config)
        try:
            game.restore(record["game_id"], record["start_time"],
                         record["move_sequence"].split())
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复: {exc}")
            return
        game.run()

    # ----- history ------------------------------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print("\nID   类型       对局双方                      开始时间             步数  状态")
        for game in games:
            matchup = (f"{names.get(game['player1_id'], game['player1_id'])} vs "
                       f"{names.get(game['player2_id'], game['player2_id'])}")
            print(f"{game['game_id']:<4} {GAME_NAMES.get(game['game_type'], game['game_type']):<8} "
                  f"{matchup:<28} {self._fmt_time(game['start_time']):<20} "
                  f"{game['total_moves']:<5} {game['status']}")
        text = self._input("输入对局ID查看详情，直接回车返回: ")
        if not text:
            return
        if not text.isdigit():
            print("请输入有效的对局ID。")
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("未找到该对局。")
            return
        self._show_game_detail(game, names)

    def _show_game_detail(self, game, names):
        if game["status"] != "finished":
            result = "进行中"
        elif game["winner_id"]:
            result = names.get(game["winner_id"], game["winner_id"])
        else:
            result = "平局"
        print("\n--- 对局详情 ---")
        print(f"对局ID: {game['game_id']}")
        print(f"游戏类型: {GAME_NAMES.get(game['game_type'], game['game_type'])}")
        print(f"玩家一: {names.get(game['player1_id'], game['player1_id'])}")
        print(f"玩家二: {names.get(game['player2_id'], game['player2_id'])}")
        print(f"开始时间: {self._fmt_time(game['start_time'])}")
        print(f"结束时间: {self._fmt_time(game['end_time'])}")
        print(f"总步数: {game['total_moves']}")
        print(f"胜负结果: {result}")
        print(f"状态: {game['status']}")
        print(f"关键步序: {game['key_move_sequence'] or '-'}")
        print(f"完整走法: {game['move_sequence'] or '-'}")
        logs = self.db.get_operation_logs(game["game_id"])
        if logs:
            print("操作日志:")
            for log in logs:
                print(f"  [{self._fmt_time(log['timestamp'])}] {log['operation_type']} {log['detail']}")

    # ----- analysis -------------------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日对局频率排行（滑动窗口）")
            print("2. 胜率统计")
            print("3. 开局热力图")
            print("4. 高频走法序列挖掘")
            print("5. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = self._read_choice("请选择: ", range(0, 6))
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._show_patterns()
            else:
                self._export()

    def _choose_game_type(self, allow_all=True):
        print("游戏类型: 1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        valid = range(0, 3) if allow_all else range(1, 3)
        choice = self._read_choice("请选择: ", valid)
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天暂无对局数据。")
            return
        print("排名  玩家            场次")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<5} {name:<15} {count}")

    def _show_win_rates(self):
        game_type = self._choose_game_type()
        print("玩家胜率:")
        for player in self.player_manager.list_players():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {player.name:<15} {rate * 100:6.2f}%")
        print("统计周期: 1. 周  2. 月")
        period = "weekly" if self._read_choice("请选择: ", range(1, 3)) == 1 else "monthly"
        stats = self.analytics.get_win_rate_statistics(period, game_type)
        if not stats:
            print("暂无已结束的对局数据。")
            return
        print("游戏类型   周期            对手水平   场次  胜率")
        for stat in stats:
            print(f"{GAME_NAMES.get(stat['gameType'], stat['gameType']):<10} {stat['period']:<15} "
                  f"{stat['opponentLevel']:<10} {stat['battles']:<5} {stat['winRate'] * 100:6.2f}%")

    def _show_heatmap(self):
        game_type = self._choose_game_type(allow_all=False)
        heatmap = self.analytics.get_opening_heatmap(game_type)
        print(self.analytics.render_heatmap(heatmap))

    def _show_patterns(self):
        game_type = self._choose_game_type()
        patterns = self.analytics.mine_sequence_patterns(game_type=game_type)
        if not patterns:
            print("未发现满足最小支持度的高频走法序列。")
            return
        print("游戏类型   高频走法序列                 支持度(对局数)")
        for pattern in patterns[:30]:
            print(f"{GAME_NAMES.get(pattern['gameType'], pattern['gameType']):<10} "
                  f"{pattern['patternSequence']:<28} {pattern['support']}")

    def _export(self):
        path = self._input(f"请输入导出路径（默认 {EXPORT_DEFAULT}）: ") or EXPORT_DEFAULT
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"分析结果已导出到: {path}")

    # ----- system settings ------------------------------------------------------------------------
    def system_settings(self):
        while True:
            print("\n========== 系统配置 ==========")
            print(f"1. 切换棋盘显示风格（当前: {STYLE_NAMES.get(self.config.get_board_style())}）")
            print("2. 玩家档案管理")
            print("3. 清空所有数据（恢复默认状态）")
            print("0. 返回")
            choice = self._read_choice("请选择: ", range(0, 4))
            if choice == 0:
                return
            if choice == 1:
                self._change_style()
            elif choice == 2:
                self._manage_players()
            else:
                self._clear_all()

    def _change_style(self):
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = self._read_choice("请选择显示风格: ", range(1, 4))
        style = BOARD_STYLES[choice - 1]
        if self.config.set_board_style(style):
            print(f"棋盘显示风格已切换为: {STYLE_NAMES[style]}")

    def _manage_players(self):
        print("\n当前玩家档案:")
        players = self.player_manager.list_players()
        if not players:
            print("  (暂无)")
        for player in players:
            print(f"  {player.name} [{player.player_id}]")
        self.delete_player() if players else None

    def _clear_all(self):
        confirm = self._input("此操作将删除全部对局与玩家数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
