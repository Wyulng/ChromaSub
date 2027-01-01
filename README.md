# ChromaSub

**ChromaSub** 是一款面向视觉小说 / Galgame 的轻量 Windows 透明双语字幕叠加层。它不修改游戏文件，也不调用任何大模型翻译接口；玩家继续使用汉化补丁或文本钩子，ChromaSub 负责把原文与译文渲染成接近粉丝向双语视频的 Style A 字幕，并按角色发色自动生成描边与微光。

**English overview.** ChromaSub is a Windows always-on-top, click-through bilingual subtitle overlay for visual novels. It tracks the game client rect, accepts text from LunaTranslator WebSocket, TextractorCLI, or the clipboard, cleans Kirikiri-style hooked text, samples character hair color, and caches per-game palettes locally. It does not patch game files and does not call LLM translation APIs.

## 功能一览

- 无边框、置顶、鼠标穿透叠加层（`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST`），自动跟随目标游戏窗口客户区
- 默认 **纯透明** 模式：游戏原有对话框背景可原样透出（建议配合 LunaTranslator「清除游戏内显示的文字」）
- 托盘可切换可选的 **深蓝半透明渐变遮罩**（`#101C3E`，仅绘制底部约 28% 对话框区域，顶部透明 → 底部约 92%；左缘约 19% 处做柔和羽化，避开左下头像。默认启动仍为纯透明，不绘制遮罩）
- 默认 **避让左下头像**：字幕块左内边距约为客户区宽度的 19%；托盘可切换为 **贴左**
- Style A 排版：角色名徽章 + 4px 发色强调条；日文较小在上、中文较大加粗在下；白字 + 深饱和描边 + 低强度微光。默认字号随窗口高度缩放，在 1440×810 下约为角色名 18、日文 14、中文 20
- 未检测到说话人时自动进入旁白模式（宋体 / Noto Serif CJK，中性描边）
- 三种文本输入：LunaTranslator 本地 WebSocket、TextractorCLI（stdin 使用 UTF-16LE）、剪贴板监视
- 文本清洗：说话人去重、`恵`/`惠` 等异体字归一化缓存键、先抽出 `GetTextExtentPoint32W` 有效双语再去掉尾部测宽碎片、过滤时间戳/菜单/渐进前缀口吃、中日文分行
- 自动发色采样：先看左下角立绘胸像，再回退到画面中上头部；过滤肤色/近黑/近白/背景；黑发、银发、纯 CG 场景使用可读回退色
- 按游戏保存本地调色板 `palettes/<game_slug>.json`，支持托盘手动改色
- 独立 Demo / Preview 模式，无需启动游戏即可预览字幕样式

## 环境要求

- Windows 10 / 11
- Python 3.10 或更高版本（安装时勾选 **Add python.exe to PATH**）
- 可选：LunaTranslator，或 Textractor / TextractorCLI

本仓库的核心清洗、分行、采样与调色板逻辑可在其他系统上跑单元测试；叠加层、窗口跟随与 Textractor 注入面向 Windows。

## Windows 启动步骤

1. 克隆或下载本仓库，进入项目目录。
2. 安装依赖：

```bat
python -m pip install -r requirements.txt
```

3. 启动：

```bat
python -m chromasub
```

也可以直接双击 `run_chromasub.bat`。首次运行若缺少依赖，脚本会自动执行 `pip install`。

4. 无游戏预览：

```bat
python -m chromasub --demo
```

或启动后在系统托盘菜单中打开 **演示 / 预览模式**。

5. 托盘图标可完成：
   - 附加游戏窗口
   - 选择文本来源（LunaTranslator / TextractorCLI / 剪贴板）
   - 纯透明 ↔ 深蓝渐变遮罩
   - 避让左下头像 ↔ 贴左
   - 字号、垂直偏移、日文/中文上下顺序
   - 覆盖当前角色发色、重新采样
   - 演示模式与退出

配置写在 `%APPDATA%\ChromaSub\config.json`，角色调色板写在 `%APPDATA%\ChromaSub\palettes\`。

## 与 LunaTranslator 配对（《橘光柠水随想曲》等 Kirikiri Z）

推荐流程，适用于 `limelight_lj.exe` 这类 32 位 Kirikiri Z 游戏：

1. 启动游戏，再启动 LunaTranslator。
2. 在 LunaTranslator 中选择游戏进程并附加。Kirikiri Z 常见可用线程包括 `KiriKiriZ` 与 `GetTextExtentPoint32W`。
3. 打开 LunaTranslator **设置 → 文本输入 / 网络服务**，启用网络服务。默认端口 **2333**。
4. 如需纯透明叠加，打开 LunaTranslator 的 **清除游戏内显示的文字**，让游戏自己的对话框底还在、原文被清掉。
5. 启动 ChromaSub，托盘中：
   - **附加游戏窗口** → 选择游戏标题（例如带「橘光柠水随想曲」的窗口）
   - **文本来源** → `LunaTranslator WebSocket`
   - 如端口不是 2333，用 **Luna 端口** 改成实际端口
6. ChromaSub 会连接：
   - `ws://127.0.0.1:2333/api/ws/text/origin`
   - `ws://127.0.0.1:2333/api/ws/text/trans`
7. 推进一句对话。叠加层应显示角色名、日文原句与中文译文。首次遇到新角色时会截取游戏客户区采样发色，并写入该游戏的 JSON 缓存。

若游戏原文无法清除，在托盘中切换到 **深蓝半透明渐变遮罩**。该遮罩只覆盖底部对话框区域，上半屏保持透明，左缘羽化过渡，同时保持无硬黑框。默认启动仍为纯透明。默认字幕与遮罩都会避开左下说话人头像。

## 与 TextractorCLI 配对

1. 下载 Textractor，确认目录中有 `TextractorCLI.exe`（需与对应位数的 hook DLL 放在一起）。
2. 启动游戏。
3. 启动 ChromaSub，托盘 **选择 TextractorCLI.exe…**，再把文本来源切到 **TextractorCLI**。
4. **附加游戏窗口**。ChromaSub 会启动 CLI，并以 UTF-16LE 向 stdin 写入：

```text
attach -P<pid>
```

5. 优先采用 `GetTextExtentPoint32W` / `KiriKiriZ` 等钩子文本。若游戏是 32 位，请使用 32 位 TextractorCLI。

## 剪贴板回退

任何能把钩取文本写入剪贴板的工具都可以作为回退源。托盘将文本来源设为 **剪贴板监视** 后，复制出的新句子会进入同一套清洗与双语分行流程。

## 文本清洗说明

实机 Kirikiri Z 钩取常见噪声包括：

- 说话人重复：`【 惠凪 】【 惠凪 】`
- 中日文粘连：`【 雪鹰 】 「做饭吗…」「料理か…。」`
- `GetTextExtentPoint32W` 说话人前缀测宽噪声与尾部交错碎片
- 存档/设置界面的时间戳、按钮文字与渐进前缀口吃（如 `自自定自定义`）

ChromaSub 会先抽出有效说话人与双语引号对，再做重复/乱码检测与质量评分；时间戳和 UI 文字不会锁定主线程，也不会覆盖当前字幕。自动选择可在更好的对话线程出现时恢复。缓存键会把 `恵凪` 与 `惠凪` 视为同一角色。

## 发色采样与调色板

- 仅在当前游戏缓存中还没有该角色时截取窗口客户区
- 先检查左下角说话人胸像是否同时具备肤色与发色特征；否则改采画面中上立绘头部
- 过滤肤色、近黑、近白和背景色后，取主发色簇
- 由发色推导高对比深饱和描边与克制微光。例如采样 `#E3AEB0` 会得到接近 `#6B292D` 的描边与 `#EB7C81` 的微光
- 黑发、白发、银发或纯 CG 场景使用可读回退色
- 用户可在托盘中覆盖当前角色颜色，结果写回 JSON，之后保持稳定

仓库测试使用程序生成的合成立绘，不提交受版权保护的游戏截图。

## 开发与测试

```bat
python -m pip install -r requirements.txt
python -m pytest -q
```

测试覆盖：

- 文本清洗与说话人去重
- 中日文分行与 Luna 原文/译文配对（含无引号旁白）
- 发色采样（合成胸像 / 黑发 / 银发 / 纯 CG）
- 描边与微光推导
- 调色板 JSON 读写
- TextractorCLI UTF-16LE 命令、Usage/系统行过滤、线程评分与可恢复自动选择
- 说话人线程缓冲（不提前改当前字幕/配色）、菜单栏加速键过滤、短重复字符过滤
- 时间戳/UI 标签/渐进前缀口吃过滤、存档界面切回对话后的主线程恢复
- 左下头像避让几何、默认纯透明、可选底部渐变遮罩与左侧羽化、默认字号随窗口高度缩放
- Windows DPI 物理像素到 Qt 逻辑坐标换算
- Style A 离屏预览渲染

## 项目结构

```text
chromasub/
  adapters/     LunaTranslator WS、TextractorCLI、剪贴板
  color/        发色采样、描边/微光、调色板缓存
  text/         清洗、去重、中日文分行
  ui/           透明叠加层、托盘、Style A 绘制
  win32/        窗口枚举、客户区跟随、截图、点击穿透
  demo.py       无游戏演示画面与示例台词
tests/          自动化单元测试
run_chromasub.bat
```

## 许可与边界

ChromaSub 只做本地字幕呈现与发色采样，不注入汉化补丁、不改游戏资源、不上传台词。请仅对你有权运行的游戏与文本源使用本工具。
