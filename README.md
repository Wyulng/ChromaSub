# ChromaSub

**ChromaSub** 是面向 Kirikiri 2 / Kirikiri Z 视觉小说的进程内字幕样式插件。它不改游戏目录、不替换 `lllj_zh.exe` / `lllj_zh.dll`，也不再使用外部 Textractor + PySide6 叠加层。插件注入后直接改写对话消息层的文字描边、微光与字号，并保留游戏原来的深蓝半透明对话框背景。

引擎加载和游戏字幕排版分开计算。官方发行引擎能注入并执行 TJS，不等于每个游戏的字幕都能按《橘光柠水随想曲》的布局显示。

**English overview.** ChromaSub is a native in-process plugin for Kirikiri 2 / Kirikiri Z. A loader injects a matching 32-bit or 64-bit DLL into a running Kirikiri window (or launches the game first). The DLL discovers `iTVPFunctionExporter*`, subclasses the main window, and runs an embedded TJS2 runtime on the UI thread. Dialogue restyling is verified on 橘光柠水随想曲. Official engine load success is recorded separately from game subtitle layout. Game files stay untouched.

## 为什么改成进程内插件

旧版外部叠加层会和游戏原文叠在一起，也容易挡住存档 / 设置等 UI。现在的实现：

- 只挂钩 `kag.drawName` 与 `kag.fore.messages[0]` / `kag.back.messages[0]`
- 不碰存档、读档、设置、菜单用的 `DialogLayer`
- 说话人为空或空白时立刻切到白字、纯黑描边和黑色阴影的旁白配色，不会沿用上一位角色的发色
- 保留原字体绘制函数的对象上下文，样式绘制失败时尝试原参数，原始错误不会被当作空白文字处理

## 架构

```text
chromasub_loader.exe / chromasub_loader64.exe
        │  --attach / --pid / --launch / --reload / --detach
        ▼
目标进程：位数匹配的 Kirikiri 主窗口
        │  LoadLibrary 注入，零游戏目录改动
        ▼
chromasub_krkr.dll / chromasub_krkr64.dll
        ├─ 查找 iTVPFunctionExporter*
        │    1) GetProcAddress：TVPGetFunctionExporter 或 _TVPGetFunctionExporter@0
        │    2) 若主程序无导出表：先扫描已加载的 V2Link 插件，再扫描主模块
        │    3) 官方最小宿主若导出表尚未初始化，调用引擎内部的导出表初始化后再查询
        ├─ QueryFunctionsByNarrowString 解析 TJS API
        │    （Kirikiri Z ABI：__cdecl，this 作为第一个栈参数；官方 KR2 2.32 r2 实测可用）
        ├─ 子类化 TVPMainWindow 或 Kirikiri 2 的 TTVPWindowForm，用 WM_APP 把 TJS 执行限制在 UI 线程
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
- `plugin.log.ready` 为运行时确认文件。内容为 `ready` 表示对话挂钩已安装；内容为 `engine` 表示 TJS 已执行，但当前宿主没有完成对话挂钩。旧版外部字幕配置请先备份，再使用本项目的配置字段。已绘制的文字通常从下一句开始更新。

## 简体中文缺字回退

简中正文、简中副字幕和简中姓名优先用得意黑。构建时通过 FontTools 读取随附 TTF 的 Unicode 字符表。遇到缺字时用系统微软雅黑加粗、倾斜并缩至原字号的约 91%，沿用相同的描边与微光。连续同字体的字合并绘制，按实际字宽衔接。日文和繁体中文保持原有字体。

微软雅黑不随插件分发。系统没有微软雅黑或两款字体都不含目标字符时，显示结果取决于系统与游戏的字体支持。更换得意黑文件后需重新构建 DLL。Windows 上可用 `python -m pip install fonttools` 安装构建依赖。

## 交叉编译

在 Ubuntu 上：

```bash
sudo apt-get install -y mingw-w64 g++ make python3 python3-fonttools
make windows
make windows64
```

产物：

- `dist/chromasub_krkr.dll`
- `dist/chromasub_loader.exe`
- `make windows64` 另产出 `dist/chromasub_krkr64.dll` 与 `dist/chromasub_loader64.exe`

32 位产物使用 `i686-w64-mingw32-g++`，64 位产物使用 `x86_64-w64-mingw32-g++`。请把对应位数的 loader 和 DLL 放在同一目录。

## Windows 使用

先启动游戏，或让 loader 代为启动。不要把 DLL 复制进游戏目录去替换原文件。

```bat
:: 附加到已经打开的 32 位 Kirikiri 窗口（TVPMainWindow 或 Kirikiri 2 的 TTVPWindowForm）
chromasub_loader.exe --attach

:: 64 位 Kirikiri Z 使用对应位数的 loader
chromasub_loader64.exe --attach

:: 指定 PID。64 位进程改用 chromasub_loader64.exe
chromasub_loader.exe --pid 1234

:: 启动游戏 / 启动器，等待 TVPMainWindow 与插件就绪后自动附加
chromasub_loader.exe --launch "D:\Games\Limelight\lllj_zh.exe"

:: 修改 %APPDATA%\ChromaSub\config.json 后热重载
chromasub_loader.exe --reload
chromasub_loader64.exe --reload

:: 恢复原 TJS 方法与窗口过程并卸载 DLL
chromasub_loader.exe --detach
chromasub_loader64.exe --detach
```

《橘光柠水随想曲》可用 `--launch` 指向汉化启动器；loader 会等待真正的 `TVPMainWindow`（通常是 32 位 `limelight_lj.exe`）再注入。

## 游戏内快捷开关

通过 `--launch` 启动游戏或用 `--attach` 加载插件后，在游戏窗口按 **Alt + F8** 切换美化字幕与原版字幕。长按只切换一次。支持 `redrawText` 的游戏会立即重绘当前台词。快捷键仅在插件已加载、游戏窗口位于前台时生效。单独按 F8 仍交给游戏。Ctrl + F8 不再切换字幕。

### 双语续行识别

插件在每个原始行的首字绘制时读取游戏字体，辅助判断该行属于主字幕还是副字幕。这样，即使旁白续行没有缩进，也可以按语言合并后再换行。识别用的字体无需随插件安装，最终绘制字体保持不变。

| 语言 | 可识别的原生字体示例 |
| --- | --- |
| 简中 | 微软雅黑、宋体、新宋体、黑体、等线、楷体、仿宋、思源黑体、思源宋体、Noto Sans CJK SC |
| 繁中 | 微軟正黑體、細明體、新細明體、標楷體、思源黑體、思源宋體、PingFang TC、Noto Sans CJK TC / HK |
| 日语 | ＭＳ ゴシック、ＭＳ 明朝、游ゴシック、游明朝、メイリオ、IPAex、源ノ角ゴシック、源ノ明朝、Noto Sans CJK JP |

识别支持常见英文别名、全半角拉丁字母、字重后缀和竖排前缀 `@`。字体列表取第一个非空名称。未知字体或未标明地区的通用 CJK 字体按原有行首坐标判断。若游戏在两种语言间共用同一字体且续行没有缩进，仅靠这些信息无法可靠区分。

### 手动校正角色发色

开启字幕美化后，在角色说话时按 **Alt + F9** 打开 Windows 调色板。标题显示当前角色和原始色值。可点选颜色或输入 RGB 数值，选取角色的发色即可，插件会自动计算描边和微光。

- **吸管取色** 暂时隐藏调色板。左键点选游戏画面里的头发，所点像素的颜色会回填到预览和 RGB 输入框，可重复取色或微调。取色中按 Esc 或右键返回调色板，保留之前的预览。建议避开高光、阴影和轮廓线。
- **确定** 保存该角色的发色并更新当前字幕。**取消** 或 Esc 放弃本次修改。
- **恢复默认** 移除该角色的手动校正。若 `config.json` 中有对应的 `colorOverrides` 则优先使用，否则恢复自动采样。
- 设置单独保存在 `%APPDATA%\ChromaSub\hair-*.txt`，按游戏可执行文件路径和规范化后的说话人名称区分。移动游戏或使用不同译名可能需要重新设置。旁白不支持单独调色。
- 调色板打开时请先关闭它再卸载插件。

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

下面是 2027-01-02 在《橘光柠水随想曲》里拍到的样式字幕。这张图只证明这个游戏的排版，不代表其他 Kirikiri 游戏也会按同样布局显示。

![《橘光柠水随想曲》中的样式字幕](docs/limelight-styled-subtitle.png)

汉化版的日语、简体中文、繁体中文都可作主语言。副语言选“无”或与主语言相同时只绘制主语言。两种语言不同时，副语言在上、主语言放大在下。用游戏的 X 键交换主次。切换语言会重建字符缓存。

- 说话人保留游戏原生的【名字】和横向位置，姓名层与首行字幕间距不足时自动上移，关闭美化后恢复原位，沿用主字幕字体、描边与微光，不添加底图。1920 像素宽的剧情正文层使用白字、角色色描边和微光。日语使用 Yu Gothic，简中使用[得意黑 v2.0.1](https://github.com/atelier-anchor/smiley-sans/releases/tag/v2.0.1)（随 DLL 保留同目录下的 `fonts/` 文件夹及 SIL OFL 1.1 许可证，仅在游戏进程内加载，加载失败时使用微软雅黑），繁中使用 Microsoft JhengHei。简中、日语和繁中的主副字幕按绘制字体的实际像素宽度换行，1920 像素画面从横坐标 400 开始，行宽上限为 1200 像素。仅在无法测量时按字号估算。逐字显示时每行从固定左边界向右追加，双语模式预留两行副字幕空间，句末不重新居中，简中得意黑加粗，默认主字幕增大 3 像素、副字幕增大 2 像素。
- 主语言以 39 × mainLangFontScale 计算字号，默认约 44 个内部像素。fontSize 大于零时优先使用指定字号。副语言使用 26 × subLangFontScale，默认约 31 个内部像素。
- 主副语言的起始字号范围分别为 34–48、26–34。长句会缩小以留出按钮区域。outlineStrength 调整主语言描边，副语言使用 2 个内部像素。glowStrength 为零时关闭微光。
- 插件保留游戏逐字输出的间隔，关闭临时小字的淡入效果。排版按实测的行起点、缩进和字距还原。其他版本补丁、特殊排版或非标准字距可能需要重新校准。
- 用 Node.js 运行 `node tests/test_dual.cjs` 检查 12 种设置及流式绘制逻辑。字体和颜色仍需在游戏中检查。

## 官方引擎兼容

2027-01-02 用官网仍可下载的官方包实测。下面只表示该官方引擎能加载插件并执行 TJS。字幕排版仍只对《橘光柠水随想曲》负责。

| 官方版本 | 位数 | 引擎加载 | 说明 |
| --- | --- | --- | --- |
| Kirikiri 2.32 r2 | 32 | 通过 | 直接导出 `TVPGetFunctionExporter`，窗口类 `TTVPWindowForm` |
| Kirikiri Z 1.0.0.1 | 32 | 通过 | 直接导出 `_TVPGetFunctionExporter@0` |
| Kirikiri Z 1.1.0.2、1.2.0.3 | 32 | 通过 | 无公开导出，扫描主模块并初始化导出表 |
| Kirikiri Z 1.3.0.4、1.3.1.5、1.3.2.6、1.3.3.7、1.4.0.8 | 32 / 64 | 通过 | 64 位需 `chromasub_loader64.exe` 与 `chromasub_krkr64.dll` |
| Kirikiri 2.32 r1、2.31、2.30、2.28、2.22 及更早 | — | 未验证 | 本次没有核到可下载的官方二进制 |

官方最小 TJS 宿主没有 `global.kag`，回执为 `engine`。官方 KAG3 宿主能出现 `global.kag`，但官方 KAG 没有 `drawName`，运行时不会安装对话挂钩。这两项都不算游戏排版通过。

英文镜像上的 `kr2_232r2.zip` 大小与官方记录不符，未用作样本。Kirikiri Z 测试包、月度包和 Ver.2 不在本次官方正式版范围内。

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

GitHub Actions 在 `ubuntu-latest` 上安装 `mingw-w64`，交叉编译 32 位和 64 位 DLL / EXE，并运行上述测试。

## 项目结构

```text
src/common/          发色、描边、配置、JSON、异体字（可在 Linux 上单测）
src/plugin/          chromasub_krkr.dll / chromasub_krkr64.dll
src/loader/          chromasub_loader.exe / chromasub_loader64.exe
tjs/                 嵌入 DLL 的 TJS2 运行时
tests/               单元测试
config.example.json
```

## 许可与边界

ChromaSub 只做本地字幕呈现与发色采样，不修改游戏资源、不上传台词。请仅对你有权运行的游戏使用本工具。
