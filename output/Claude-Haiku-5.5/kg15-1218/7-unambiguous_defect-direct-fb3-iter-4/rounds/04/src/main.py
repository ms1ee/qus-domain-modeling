"""Command line entry point: game lobby and system menus."""
import os
import sys
import time

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import ConfigManager, VALID_BOARD_STYLES  # noqa: E402

PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")

STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def read_choice(prompt, low, high):
    """Read an integer in [low, high], re-prompting on invalid input."""
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and low <= int(raw) <= high:
            return int(raw)
        print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    """Main menu controller."""

    MENU = [
        "开始新对局",
        "继续对局",
        "查看历史数据",
        "数据分析中心",
        "退出系统",
    ]

    def __init__(self, db, config):
        self.db = db
        self.config = config
        self.players = PlayerManager(db)
        self.analytics = AnalyticsCenter(db)

    def run(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局（上次退出时保存），"
                  "可通过“继续对局”恢复。")
        while True:
            print("\n========== 棋类对战与数据统计系统 ==========")
            for index, label in enumerate(self.MENU, start=1):
                print(f"  {index}. {label}")
            choice = read_choice("请输入功能编号(1-5): ", 1, 5)
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                self.config.save()
                print("感谢使用，再见！")
                return

    # ----- helpers -------------------------------------------------------

    def _create_player(self):
        name = input("请输入新玩家名称(1-12个字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长、重复，或玩家数量已达上限。")
        else:
            print(f"玩家 {player.name} 创建成功（编号 {player.player_id}）。")
        return player

    def _choose_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"--- {title} ---")
            if not players:
                print("  (暂无玩家)")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            raw = input("输入玩家编号选择，n 新建玩家，0 返回: ").strip()
            if raw == "0":
                return None
            if raw.lower() == "n":
                player = self._create_player()
                if player is not None and player.player_id != exclude_id:
                    return player
                continue
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    print("该编号不存在，请重新输入。")
                    continue
                if player.player_id == exclude_id:
                    print("两名玩家不能相同。")
                    continue
                return player
            print("输入无效，请输入玩家编号。")

    def _play(self, game):
        winner = game.run()
        if game.finished:
            if winner is not None:
                print(f"本局结束，胜者：{winner.name}")
            else:
                print("本局结束，和棋或已认输。")
        else:
            print("对局已保存。")
        return winner

    # ----- menu actions --------------------------------------------------

    def start_new_battle(self):
        print("1. 五子棋  2. 中国象棋  3. 玩家与系统设置  0. 返回")
        choice = read_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        if choice == 3:
            self.system_config()
            return
        player1 = self._choose_player("选择玩家1（五子棋黑方 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._choose_player("选择玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        if choice == 1:
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("--- 未完成的对局 ---")
        for record in unfinished:
            print(f"  编号 {record['game_id']}  {GAME_NAMES.get(record['game_type'], '')}  "
                  f"已走 {record['total_moves']} 手  开始于 {format_time(record['start_time'])}")
        game_id = read_choice("请输入要继续的对局编号(0返回): ", 0,
                              max(r["game_id"] for r in unfinished))
        if game_id == 0:
            return
        record = next((r for r in unfinished if r["game_id"] == game_id), None)
        if record is None:
            print("该对局不存在或已结束。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game_cls = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config)
        try:
            game.restore(record["game_id"], record["move_sequence"], record["start_time"])
        except ValueError as exc:
            print(f"对局记录损坏，无法恢复：{exc}")
            return
        self._play(game)

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        print(f"{'编号':>4} {'类型':<8} {'玩家1':<10} {'玩家2':<10} {'开始时间':<17} "
              f"{'结束时间':<17} {'步数':>4} {'胜者':<10} {'状态':<8} 关键走法序列")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            sequence = g["move_sequence"] or ""
            if len(sequence) > 40:
                sequence = sequence[:40] + "..."
            status = "已结束" if g["status"] == "finished" else "进行中"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{names.get(g['player1_id'], '?'):<10} {names.get(g['player2_id'], '?'):<10} "
                  f"{format_time(g['start_time']):<17} {format_time(g['end_time']):<17} "
                  f"{g['total_moves']:>4} {winner:<10} {status:<8} {sequence}")

    def analysis_center(self):
        while True:
            print("--- 数据分析中心 ---")
            print("  1. 近7日对局频次排行")
            print("  2. 胜率统计")
            print("  3. 五子棋开局热力图与高频走法序列")
            print("  4. 导出分析结果为CSV")
            print("  0. 返回")
            choice = read_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                ranking = self.analytics.get_activity_ranking(7)
                if not ranking:
                    print("近7日暂无对局记录。")
                for rank, (name, count) in enumerate(ranking, start=1):
                    print(f"  第{rank}名  {name}  对局数 {count}")
            elif choice == 2:
                self._win_rate_report()
            elif choice == 3:
                result = self.analytics.get_opening_heatmap("gomoku")
                print(AnalyticsCenter.render_heatmap(result["grid"]))
                print("高频走法序列（PrefixSpan）:")
                if not result["sequences"]:
                    print("  暂无足够数据。")
                for pattern, support in result["sequences"]:
                    print(f"  {' -> '.join(pattern)}  (支持度 {support})")
            else:
                path = self.analytics.export_csv(EXPORT_PATH, days=7)
                print(f"分析结果已导出至: {path}")

    def _win_rate_report(self):
        player = self._choose_player("选择要统计的玩家")
        if player is None:
            return
        type_options = {"1": None, "2": "gomoku", "3": "xiangqi"}
        print("对局类型: 1. 全部  2. 五子棋  3. 中国象棋")
        key = str(read_choice("请选择: ", 1, 3))
        game_type = type_options[key]
        label = GAME_NAMES.get(game_type, "全部")
        print(f"{player.name}（{label}）总胜率: "
              f"{self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按周胜率:")
        for label_key, rate in weekly.items():
            print(f"  {label_key}: {rate:.2%}")
        print("按月胜率:")
        for label_key, rate in monthly.items():
            print(f"  {label_key}: {rate:.2%}")
        print("按对手等级胜率:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print(f"  {level}: {rate:.2%}")

    def system_config(self):
        while True:
            style = self.config.get_board_style()
            print("--- 系统设置 ---")
            print(f"  1. 切换棋盘显示样式（当前: {STYLE_NAMES.get(style, style)}）")
            print("  2. 玩家管理")
            print("  3. 清空全部系统数据")
            print("  0. 返回")
            choice = read_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                print("  1. 紧凑  2. 标准  3. 扩展")
                pick = read_choice("请选择样式: ", 1, 3)
                self.config.set_board_style(VALID_BOARD_STYLES[pick - 1])
                self.config.save()
                print("显示样式已更新。")
            elif choice == 2:
                self._player_management()
            else:
                confirm = input("该操作将删除所有玩家与对局数据，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_default()
                    self.config.save()
                    print("系统数据已清空，恢复默认设置。")
                else:
                    print("已取消清空操作。")

    def _player_management(self):
        while True:
            print("--- 玩家管理 ---")
            print("  1. 列出玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = read_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  {player.player_id}. {player.name}")
            elif choice == 2:
                self._create_player()
            else:
                raw = input("请输入要删除的玩家编号: ").strip()
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：编号不存在。")


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    config = ConfigManager(CONFIG_PATH)
    db = DatabaseManager(DB_PATH)
    lobby = Lobby(db, config)
    try:
        lobby.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出，未完成的对局已保存，可在下次启动时恢复。")
    finally:
        config.save()
        db.close()


if __name__ == "__main__":
    main()
