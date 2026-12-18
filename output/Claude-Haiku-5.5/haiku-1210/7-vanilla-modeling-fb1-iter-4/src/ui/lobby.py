"""Game lobby: main menu, battle flow, history, analysis center and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from data.export import export_csv
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLE_NAMES


MAIN_MENU = (
    "开始新对局",
    "继续对局",
    "查看历史数据",
    "数据分析中心",
    "退出系统",
)


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_path="board_game.db", config_path="system_config.json", export_dir="exports"):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db, self.config.max_players)
        self.analytics = AnalyticsCenter(self.db)
        self.export_dir = export_dir
        self.active_game = None

    # ---------- input helpers ----------
    def _read_number(self, prompt, minimum, maximum):
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and minimum <= int(raw) <= maximum:
                return int(raw)
            print(f"输入错误：请输入 {minimum}-{maximum} 之间的数字。")

    # ---------- main loop ----------
    def run(self):
        try:
            unfinished = self.db.get_unfinished_games()
            if unfinished:
                print(f"检测到 {len(unfinished)} 个未完成对局（可能因上次异常退出），可在'继续对局'中恢复。")
            while True:
                self._show_menu()
                choice = self._read_number("请选择功能: ", 1, len(MAIN_MENU))
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                elif choice == 5:
                    print("感谢使用，再见！")
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在保存数据……")
        finally:
            self.shutdown()

    def shutdown(self):
        if self.active_game is not None:
            self.active_game.flush()
            print("未完成对局已保存，可在'继续对局'中恢复。")
            self.active_game = None
        self.config.save()
        self.db.close()

    def _show_menu(self):
        print("\n==== 棋类对战与数据统计系统 ====")
        for index, label in enumerate(MAIN_MENU, 1):
            print(f"{index}. {label}")

    # ---------- battles ----------
    def _choose_player(self, players, prompt, exclude=None):
        print("可选玩家:")
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name}")
        while True:
            index = self._read_number(f"{prompt} (1-{len(players)}): ", 1, len(players))
            player = players[index - 1]
            if exclude is not None and player.player_id == exclude.player_id:
                print("输入错误：不能选择相同的玩家。")
                continue
            return player

    def start_new_battle(self):
        players = self.players.list_players()
        if len(players) < 2:
            print("至少需要两名玩家，请先在'系统配置'中创建玩家。")
            return
        print("1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_number("请选择对局类型: ", 0, 2)
        if choice == 0:
            return
        player1 = self._choose_player(players, "选择1号玩家（黑方/红方）")
        player2 = self._choose_player(players, "选择2号玩家（白方/黑方）", exclude=player1)
        if choice == 1:
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.start()
        self._play(game)

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("没有未完成的对局。")
            return
        for index, record in enumerate(records, 1):
            name = "五子棋" if record["game_type"] == "gomoku" else "中国象棋"
            print(f"{index}. [{name}] 编号 {record['battle_id'][:8]}  开始于 {_fmt_time(record['start_time'])}  已走 {record['total_moves']} 步")
        index = self._read_number(f"请选择要恢复的对局 (1-{len(records)}，0 返回): ", 0, len(records))
        if index == 0:
            return
        record = records[index - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局中的玩家数据缺失，无法恢复。")
            return
        tokens = record["key_move_sequence"].split()
        game_class = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        try:
            game.restore(record["battle_id"], record["start_time"], tokens)
        except ValueError as error:
            print(f"恢复失败: {error}")
            return
        print("对局已恢复。")
        self._play(game)

    def _play(self, game):
        self.active_game = game
        is_xiangqi = game.GAME_TYPE == "xiangqi"
        print("命令: exit=保存并返回菜单  forfeit=认输  " + ("hint=提示" if is_xiangqi else "undo=悔棋(仅最后一步)"))
        print("落子坐标: " + ("如 h2e2（列a-i 行0-9）" if is_xiangqi else "如 H8（列A-O 行1-15）"))
        while not game.finished:
            print(game.render())
            player = game.current_player()
            print(f"当前回合: {player.name} ({game.side_label()})")
            command = input("请输入: ").strip()
            if not command:
                continue
            lowered = command.lower()
            if lowered == "exit":
                game.flush()
                self.active_game = None
                print("对局已保存，可稍后通过'继续对局'恢复。")
                return
            if lowered == "forfeit":
                _, message = game.forfeit(player)
            elif lowered == "undo":
                _, message = game.undo()
            elif lowered == "hint":
                _, message = game.get_hint()
            else:
                _, message = game.make_move(command)
            print(message)
        print(game.render())
        if game.winner is not None:
            print(f"对局结束: {game.winner.name} 获胜")
        else:
            print("对局结束: 和棋")
        self.active_game = None

    # ---------- history ----------
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            print("暂无历史对局数据。")
            return
        header = f"{'编号':<4}{'类型':<8}{'对局ID':<10}{'玩家1':<10}{'玩家2':<10}{'开始时间':<18}{'结束时间':<18}{'步数':<6}{'结果':<12}{'状态'}"
        print(header)
        for index, row in enumerate(battles, 1):
            game_name = "五子棋" if row["game_type"] == "gomoku" else "中国象棋"
            if row["status"] != "finished":
                result = "进行中"
            elif row["result"] == "draw":
                result = "和棋"
            elif row["winner_id"] == row["player1_id"]:
                result = f"{row['player1_name']} 胜"
            else:
                result = f"{row['player2_name']} 胜"
            status = "已结束" if row["status"] == "finished" else "未完成"
            print(
                f"{index:<4}{game_name:<8}{row['battle_id'][:8]:<10}"
                f"{str(row['player1_name']):<10}{str(row['player2_name']):<10}"
                f"{_fmt_time(row['start_time']):<18}{_fmt_time(row['end_time']):<18}"
                f"{row['total_moves']:<6}{result:<12}{status}"
            )
            print(f"      关键走法序列: {row['key_move_sequence'][:120]}")

    # ---------- analysis ----------
    def analysis_center(self):
        while True:
            print("\n-- 数据分析中心 --")
            print("1. 7日活跃度排名")
            print("2. 胜率统计")
            print("3. 开局序列挖掘与热力图")
            print("4. 导出分析结果(CSV)")
            print("0. 返回")
            choice = self._read_number("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_opening_analysis()
            elif choice == 4:
                self._export_analysis()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对局记录。")
            return
        print("排名  玩家            7日对局场次")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<6}{name:<16}{count}")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        player = self._choose_player(players, "选择玩家")
        print(f"{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id):.2%}")
        for game_type, label in (("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
            print(f"{label}胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        print("按月胜率:")
        for item in self.analytics.get_win_rate_by_period(player.player_id, None, "monthly"):
            print(f"  {item['period']}: {item['winRate']:.2%} ({item['games']} 局)")
        print("按对手等级胜率:")
        for item in self.analytics.get_win_rate_by_opponent_level(player.player_id):
            print(f"  {item['opponentLevel']}: {item['winRate']:.2%} ({item['games']} 局)")

    def _show_opening_analysis(self):
        print("1. 五子棋  2. 中国象棋")
        choice = self._read_number("请选择对局类型: ", 1, 2)
        game_type = "gomoku" if choice == 1 else "xiangqi"
        patterns = self.analytics.mine_opening_sequences(game_type)
        if patterns:
            print("高频开局序列（前10条）:")
            for item in patterns[:10]:
                print(f"  {item['sequence']}  支持度={item['support']}  频率={item['frequency']:.2%}")
        else:
            print("暂无足够的开局序列数据。")
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(heatmap["asciiRendering"])

    def _export_analysis(self):
        print("1. 活跃度排名  2. 胜率统计  3. 开局序列")
        choice = self._read_number("请选择导出内容: ", 1, 3)
        os.makedirs(self.export_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == 1:
            rows = [(rank, name, count) for rank, (name, count) in enumerate(self.analytics.get_activity_ranking(7), 1)]
            path = os.path.join(self.export_dir, f"activity_ranking_{stamp}.csv")
            result = export_csv(
                path, "7日活跃度排名",
                [("rank", "排名序号"), ("player_name", "玩家名称"), ("battle_count", "最近7天对局场次")],
                ["rank", "player_name", "battle_count"], rows,
            )
        elif choice == 2:
            rows = []
            for player in self.players.list_players():
                for item in self.analytics.get_win_rate_by_period(player.player_id, None, "monthly"):
                    rows.append((player.name, item["gameType"], item["periodType"], item["period"],
                                 item["opponentLevel"], round(item["winRate"], 4), item["games"]))
            path = os.path.join(self.export_dir, f"win_rate_{stamp}.csv")
            result = export_csv(
                path, "胜率统计",
                [("player_name", "玩家名称"), ("game_type", "对局类型"), ("period_type", "周期类型"),
                 ("period", "统计周期"), ("opponent_level", "对手等级"), ("win_rate", "胜率(0-1)"),
                 ("games", "对局数")],
                ["player_name", "game_type", "period_type", "period", "opponent_level", "win_rate", "games"],
                rows,
            )
        else:
            rows = []
            for game_type in ("gomoku", "xiangqi"):
                for item in self.analytics.mine_opening_sequences(game_type):
                    rows.append((game_type, item["sequence"], item["support"], item["frequency"]))
            path = os.path.join(self.export_dir, f"opening_sequences_{stamp}.csv")
            result = export_csv(
                path, "开局高频序列",
                [("game_type", "对局类型"), ("sequence", "高频走法序列"),
                 ("support", "支持度(对局数)"), ("frequency", "出现频率(0-1)")],
                ["game_type", "sequence", "support", "frequency"], rows,
            )
        print(f"导出完成: {result.fileName}")

    # ---------- system configuration ----------
    def system_config(self):
        while True:
            print("\n-- 系统配置 --")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家")
            print("4. 切换棋盘显示样式")
            print("5. 清空所有系统数据")
            print("0. 返回")
            choice = self._read_number("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print(f"创建失败：名称为空、名称重复或玩家数量已达上限({self.config.max_players})。")
                else:
                    print(f"玩家 {player.name} 创建成功。")
            elif choice == 2:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                    continue
                player = self._choose_player(players, "选择要删除的玩家")
                if self.players.delete_player(player.player_id):
                    print(f"玩家 {player.name} 已删除。")
            elif choice == 3:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for index, player in enumerate(players, 1):
                    print(f"{index}. {player.name}")
            elif choice == 4:
                self.config.next_display_style()
                self.config.save()
                print(f"当前显示样式: {DISPLAY_STYLE_NAMES[self.config.display_style]}")
            elif choice == 5:
                confirm = input("该操作将清空所有数据并恢复默认设置，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_defaults()
                    print("所有数据已清空，系统已恢复默认状态。")
                else:
                    print("已取消清空操作。")
