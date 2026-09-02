"""临时脚本：向 communicate.md 追加角色创建模块记录。"""
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "communicate.md")

ENTRY = """

---

## [REPORT-SESSION-20260815-D] 角色创建模块补齐
**发起方**: Claude
**时间**: 2026-08-15

### 背景
- 用户问「为什么没有角色创建模块」→ 排查发现：**后端完整存在**（character_creator.py 的 DnD 5e 种族/职业/背景 + roll/point_buy/custom 属性生成 + /api/characters/* 路由），但**前端 Web 从未接入**（useGameApi 无角色 API，开局不带角色名，永远用默认「冒险者」）。

### 实现
- `frontend/src/pages/CharacterCreate.tsx`（新增）：角色列表（选中「用此角色开局」）+ 创建表单（名字/种族/职业/背景/属性方式 roll·point_buy·custom，custom 提供 STR/DEX/CON/INT/WIS/CHA 六值输入 8-18）
- `useGameApi`：封装 `fetchCharacterMeta` / `listCharacters` / `createCharacter`；`startGame` 增 `characterName` 参数
- `gameStore`：增 `characterName`；`App.tsx` 增 `/character-create` 路由；`ModuleSelect` 增「🎭 角色开局」入口；`GameView` onNewGame 用所选角色
- `types/game.ts`：增 Character 相关类型

### 修复的 bug
- **角色库路径分叉**：`_get_character_db_path` 优先返回根目录 legacy `game.db`（2026-02 旧 schema），而角色 API 写入 `data/game.db` → 开局加载「DnD 角色不存在」。修复：统一用 `data_dir()/game.db`
- 根目录 stale `game.db` 移出版本库并 gitignore

### 验证
- tsc 零错误、前端构建成功；E2E：meta 8/8/5、创建（HP=11 AC=14 真实 5e 数据）、列表、带角色开局（角色数据正确写入 game_state）全通过
- 75/75 测试全绿
"""


def main():
    with open(PATH, "a", encoding="utf-8") as fh:
        fh.write(ENTRY)
    print("已追加")


if __name__ == "__main__":
    main()
