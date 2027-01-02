# ChromaSub

**ChromaSub** 是面向 32 位 Kirikiri 2 / Kirikiri Z 视觉小说的进程内字幕样式插件。它不改游戏目录、不替换 `lllj_zh.exe` / `lllj_zh.dll`，也不再使用外部 Textractor + PySide6 叠加层。插件注入后直接改写对话消息层的文字描边、微光与字号，并保留游戏原来的深蓝半透明对话框背景。

**English overview.** ChromaSub is a native 32-bit in-process plugin for Kirikiri 2 / Kirikiri Z. A static MinGW loader injects `chromasub_krkr.dll` into a running `TVPMainWindow` process (or launches the game first). The DLL discovers `iTVPFunctionExporter*`, subclasses the main window, and runs an embedded TJS2 runtime on the UI thread. Dialogue text is restyled in place (Style A: white fill, hair-colored dark outline, restrained glow). Game files stay untouched.

## 为什么改成进程内插件

旧版外部叠加层会和游戏原文叠在一起，也容易挡住存档 / 设置等 UI。现在的实现：

- 只挂钩 `kag.drawName` 与 `kag.fore.messages[0]` / `kag.back.messages[0]`
- 不碰存档、读档、设置、菜单用的 `DialogLayer`
- 说话人为空或空白时立刻切到旁白配色，不会沿用上一位角色的发色
- 保留原字体绘制函数的对象上下文，样式绘制失败时尝试原参数，原始错误不会被当作空白文字处理

## 架构

```text
chromasub_loader.exe  (32-bit, static)
        │  --attach / --pid / --launch / --reload / --detach
        ▼
目标进程 limelight_lj.exe 等 32-bit Kirikiri
        │  LoadLibrary 注入，零游戏目录改动
        ▼
chromasub_krkr.dll
        ├─ 查找 iTVPFunctionExporter*
        │    1) GetProcAddress(exe, "TVPGetFunctionExporter")
        │    2) 若主程序无导出表：扫描带 V2Link 的插件可写节，取指向主模块且 vtable[0..1] 落在 .text 的指针交集
        ├─ QueryFunctionsByNarrowString 解析 TJS API
        │    （Kirikiri Z ABI：__cdecl，this 作为第一个栈参数）
        ├─ 子类化 TVPMainWindow，用 WM_APP 把 TJS 执行限制在 UI 线程
        └─ 嵌入 chromasub_runtime.tjs
             ├─ 跟踪说话人 / 旁白
             ├─ 挂钩 messages[0].textLayer（lineLayer 与消息层自身作兼容回退）
             ├─ 优先读取角色立绘，必要时使用隐藏的子图层采样场景中央
             └─ Style A：白字 + 深饱和描边 + 克制微光，并支持双语字号缩放
```

配置与日志位于 `%APPDATA%\ChromaSub\`：

- `config.json`：开关、描边 / 微光强度、字号、角色颜色覆盖
- `plugin.log` 记录原生组件的启动与重载结果。
- `plugin.log.tjs` 记录最近 64 条脚本事件，包括说话人、取色结果和各文字层首次绘制。出现 `runtime installed` 表示正文层已安装。翻页后检查 `draw fore.text` 或 `draw back.text`。
- `plugin.log.ready` 为运行时确认文件。旧版外部字幕配置请先备份，再使用本项目的配置字段。已绘制的文字通常从下一句开始更新。

## 交叉编译

在 Ubuntu 上：

```bash
sudo apt-get install -y mingw-w64 g++ make python3
make windows
```

产物：

- `dist/chromasub_krkr.dll`
- `dist/chromasub_loader.exe`

两者都使用 `i686-w64-mingw32-g++ -static -static-libgcc -static-libstdc++`，在 Windows 上不依赖 MinGW 运行库。请把这两个文件放在同一目录。

## Windows 使用

先启动游戏，或让 loader 代为启动。不要把 DLL 复制进游戏目录去替换原文件。

```bat
:: 附加到已经打开的 32 位 Kirikiri 窗口（自动寻找 TVPMainWindow）
chromasub_loader.exe --attach

:: 指定 PID
chromasub_loader.exe --pid 1234

:: 启动游戏 / 启动器，等待 TVPMainWindow 与插件就绪后自动附加
chromasub_loader.exe --launch "D:\Games\Limelight\lllj_zh.exe"

:: 修改 %APPDATA%\ChromaSub\config.json 后热重载
chromasub_loader.exe --reload

:: 恢复原 TJS 方法与窗口过程并卸载 DLL
chromasub_loader.exe --detach
```

《橘光柠水随想曲》可用 `--launch` 指向汉化启动器；loader 会等待真正的 `TVPMainWindow`（通常是 32 位 `limelight_lj.exe`）再注入。

## 游戏内快捷开关

通过 `--launch` 启动游戏或用 `--attach` 加载插件后，在游戏窗口按 **Ctrl + F8** 切换美化字幕与原版字幕。长按只切换一次。支持 `redrawText` 的游戏会立即重绘当前台词。快捷键仅在插件已加载、游戏窗口位于前台时生效。

快捷键不修改配置文件。重载配置或重新启动后，插件使用 `config.json` 的 `enabled` 值。

## config.json

首次运行会自动写出默认配置。示例见仓库中的 `config.example.json`。

| 字段 | 含义 | 默认 |
| --- | --- | --- |
| `enabled` | 是否启用 Style A 重绘 | `true` |
| `outlineStrength` | 描边粗细，约 0.25–3.0 | `1.0` |
| `glowStrength` | 发色微光强度，0 为关闭 | `0.35` |
| `fontSize` | 正文字号像素；`0` 表示在游戏原字号上按比例放大 | `0` |
| `mainLangFontScale` | 主语言字号倍率 | `1.12` |
| `subLangFontScale` | 副语言字号倍率 | `1.18` |
| `speakerFontScale` | 角色名字号倍率 | `1.16` |
| `colorOverrides` | 角色名 → `#RRGGBB` 发色覆盖 | `{}` |

角色名会做简单异体字归一化，因此 `恵凪` 与 `惠凪` 共用同一条覆盖和缓存。

插件每秒检查一次配置文件时间戳，保存 `config.json` 后通常会自动热重载；也可以手动执行 `--reload`。

## Style A 视觉

- 正文：白色填充
- 描边：由发色推导的高对比深饱和色（例如 `#E3AEB0` → 约 `#6B292D`）
- 微光：同色相、克制饱和度的外圈，避免糊成一团
- 角色名：略放大，并使用角色色描边
- 对话框：游戏原来的深蓝渐变底保持不动

发色优先使用 colorOverrides 和角色立绘。对于透明容器或可见的 L[face]，按《橘光柠水随想曲》的画面布局尝试从场景中央取色，并检查肤色比例。多人、偏离中央、表情变化和转场可能造成偏色。无可用目标时使用中性配色。双语模式直接使用汉化版的主副语言设置。

## 橘光柠水随想曲的单语和双语排版

汉化版的日语、简体中文、繁体中文都可作主语言。副语言选“无”或与主语言相同时只绘制主语言。两种语言不同时，副语言在上、主语言放大在下。用游戏的 X 键交换主次。切换语言会重建字符缓存。

- 说话人保留游戏原生的【名字】和位置，沿用主字幕字体、描边与微光，不添加底图。1920 像素宽的剧情正文层使用白字、角色色描边和微光。日语使用 Yu Gothic，简中使用[得意黑 v2.0.1](https://github.com/atelier-anchor/smiley-sans/releases/tag/v2.0.1)（随 DLL 保留同目录下的 `fonts/` 文件夹及 SIL OFL 1.1 许可证，仅在游戏进程内加载，加载失败时使用微软雅黑），繁中使用 Microsoft JhengHei。正文栏相对整个画面水平居中，逐字显示时每行从固定左边界向右追加，双语模式预留两行副字幕空间，句末不重新居中，简中得意黑加粗，默认主字幕增大 3 像素、副字幕增大 2 像素。
- 主语言以 39 × mainLangFontScale 计算字号，默认约 44 个内部像素。fontSize 大于零时优先使用指定字号。副语言使用 26 × subLangFontScale，默认约 31 个内部像素。
- 主副语言的起始字号范围分别为 34–48、26–34。长句会缩小以留出按钮区域。outlineStrength 调整主语言描边，副语言使用 2 个内部像素。glowStrength 为零时关闭微光。
- 插件保留游戏逐字输出的间隔，关闭临时小字的淡入效果。排版按实测的行起点、缩进和字距还原。其他版本补丁、特殊排版或非标准字距可能需要重新校准。
- 用 Node.js 运行 `node tests/test_dual.cjs` 检查 12 种设置及流式绘制逻辑。字体和颜色仍需在游戏中检查。

## 测试

```bash
make test
```

覆盖：

- 发色采样（合成胸像 / 黑发 / 银发 / 纯 CG / 带 Alpha 的立绘层）
- 描边与微光推导
- `config.json` 解析与异体字归一化
- TJS2 运行时静态语法与结构检查
- 窗口消息与核心 C++ 逻辑

GitHub Actions 在 `ubuntu-latest` 上安装 `mingw-w64`，交叉编译 32 位 DLL / EXE，并运行上述测试。

## 项目结构

```text
src/common/          发色、描边、配置、JSON、异体字（可在 Linux 上单测）
src/plugin/          chromasub_krkr.dll
src/loader/          chromasub_loader.exe
tjs/                 嵌入 DLL 的 TJS2 运行时
tests/               单元测试
config.example.json
```

## 许可与边界

ChromaSub 只做本地字幕呈现与发色采样，不修改游戏资源、不上传台词。请仅对你有权运行的游戏使用本工具。
