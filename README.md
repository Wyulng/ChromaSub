# ChromaSub

**ChromaSub** 是面向 32 位 Kirikiri 2 / Kirikiri Z 视觉小说的进程内字幕样式插件。它不改游戏目录、不替换 `lllj_zh.exe` / `lllj_zh.dll`，也不再使用外部 Textractor + PySide6 叠加层。插件注入后直接改写对话消息层的文字描边、微光与字号，并保留游戏原来的深蓝半透明对话框背景。

**English overview.** ChromaSub is a native 32-bit in-process plugin for Kirikiri 2 / Kirikiri Z. A static MinGW loader injects `chromasub_krkr.dll` into a running `TVPMainWindow` process (or launches the game first). The DLL discovers `iTVPFunctionExporter*`, subclasses the main window, and runs an embedded TJS2 runtime on the UI thread. Dialogue text is restyled in place (Style A: white fill, hair-colored dark outline, restrained glow). Game files stay untouched.

## 为什么改成进程内插件

旧版外部叠加层会和游戏原文叠在一起，也容易挡住存档 / 设置等 UI。现在的实现：

- 只挂钩 `kag.drawName` 与 `kag.fore.messages[0]` / `kag.back.messages[0]`
- 不碰存档、读档、设置、菜单用的 `DialogLayer`
- 说话人为空或空白时立刻切到旁白配色，不会沿用上一位角色的发色
- 每个 TJS 回调都包在 `try / catch` 里，单句失败会回退到游戏原绘制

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
             ├─ 挂钩 messages[0].textLayer / nameLayer（lineLayer 与消息层自身作兼容回退）
             ├─ 立绘层或 L[face] 若为 1x1 EnvGraphicLayer，先 piledCopy 到临时 Layer 再采样
             └─ Style A：白字 + 深饱和描边 + 克制微光，并支持双语字号缩放
```

配置与日志位于 `%APPDATA%\ChromaSub\`：

- `config.json`：开关、描边 / 微光强度、字号、角色颜色覆盖
- `plugin.log`：插件发现、注入、每次 `drawName` 说话人、采样发色 HEX（或 override/fallback 原因）以及推导出的 outline / glow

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

发色采样顺序：当前说话人立绘层（如 `L[恵凪]`）→ 左下 `L[face]` 头像。透明像素会被丢掉，肤色、近白、近黑、低饱和背景不会进入发色簇。黑发 / 银发走可读回退色。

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
