# 运行环境差异：系统 × Mixly 版本

生成 `.mix` 之前，先搞清楚目标机器上是**哪个系统、哪个 Mixly 版本**。
不同组合的目录结构、积木定义位置、.mix 格式都不一样。

---

## 一、系统支持情况

| 系统 | 支持 | 说明 |
|---|---|---|
| Windows 7 / 10 / 11 | ✅ | 最常见，ia32 与 x64 两个包 |
| macOS | ✅ | x64（Intel）与 arm64（Apple 芯片）两个包 |
| Linux | ✅ | x64 与 arm64（国产 UOS 等发行版有实测） |
| **iOS / iPadOS** | ❌ | **官方明确不支持** |
| Android | ❌ | 官方明确不支持 |
| 树莓派 | ❌ | 官方明确不支持 |

> 官方 FAQ 原文：「Mixly 软件不支持在安卓手机、安卓平板、苹果手机、苹果平板等移动设备上运行。Mixly 软件也不支持在树莓派上运行。」

**macOS（苹果电脑）和 iOS（苹果平板/手机）是两回事**，前者可以，后者不行。

---

## 二、安装位置：没有固定路径

这是最容易踩的坑。

| 系统 | 实际情况 |
|---|---|
| Windows | 通常解压到某盘根目录、桌面或 Program Files |
| macOS | **解压到任意位置运行**，官方脚本是 `cd [path]` 让用户自己填 |
| Linux | **解压到任意位置运行**（如 `~/mixly2.0` 或桌面） |

官方一键更新脚本（Linux x64 版）里是这样写的：

```bash
echo "例如：当前mixly2.0文件夹路径为/Users/xxx/mixly2.0，则对应指令为 cd /Users/xxx/mixly2.0"
```

**结论：不要试图硬编码安装路径，必须搜索。** `check_env.py` 做的就是这件事。

macOS 上还要注意：如果是 `.app` 包，真实内容在 `<包>/Contents/Resources/app/`，
而且系统可能有隔离属性需要解除：

```bash
sudo xattr -r -d com.apple.quarantine /path/to/Mixly.app
```

---

## 三、版本差异：2.x vs 3.x

### 目录结构

| 版本 | 板卡目录 | 积木定义 | 代码生成器 |
|---|---|---|---|
| 3.x | `<app>/src/boards/`（复数） | `<app>/src/boards/default_src/<板卡>/blocks/` | `<app>/src/boards/default_src/<板卡>/generators/` |
| 2.x | `<app>/board/`（单数） | `<app>/board/<板卡>/blocks/` | `<app>/board/<板卡>/generators/` |

> 2.x 的单数 `board/` 这个细节，来自官方一键更新脚本里的路径
> `resources/app/board/arduino_esp8266/index_board_Arduino_ESP8266.html`。

### 积木定义写法

| 版本 | 写法 |
|---|---|
| 3.x 原生 | `export const controls_if = { ... }` |
| 第三方库（跨版本通用） | `Blockly.Blocks['XXX'] = {...}` / `Blockly.Arduino.forBlock.XXX = function(){...}` |

**校验时两种写法都要认**，否则第三方库的积木会被误判成未定义。

### 版本号的坑

三个来源都可能不一致，脚本会并列列出：

| 来源 | 实测结果 | 可靠性 |
|---|---|---|
| 目录名 | `Mixly3.0-win32-x64-rc0` | 较可靠 |
| `<app>/package.json` | `2.0rc3` | ❌ **不可靠** |
| `<安装目录>/version` | `19.0.6` | ❌ 这是 Electron 版本，不是 Mixly 版本 |

真正确认版本，请看 Mixly 的「关于」页面。

---

## 四、.mix 文件头的 version 不是硬约束

实测 Mixly 3.0 rc0 安装包自带的 2630 个样本，按板卡族统计格式版本：

| 板卡族 | 样本数 | version 分布 |
|---|---|---|
| Arduino AVR | 338 | rc2 x165 / Beta11 x137 / rc3 x22 / rc4 x10 |
| Python ESP32-C2 | 441 | **rc4 x226 / 3.0 rc0 x207** / Mixly3.0 x8 |
| Python ESP32-S3 | 166 | **3.0 rc0 x155 / rc4 x11** |

同一个板卡的样本里，2.0 rc4 和 3.0 rc0 混着出现，都能打开。

**结论：**
- 文件头 `version` 只是「存盘来源」的历史标记，Mixly 读取时是兼容的
- 3.0 能打开 2.0 的文件，**反过来不行**
- 混版本教室统一输出 **2.0 rc4** 最保险
- 真正决定能否打开的是**积木类型有没有定义** → 用 `verify_mix.py` 校验

---

## 五、mfile.js：格式的权威说明

`<app>/src/common/modules/mixly-modules/common/mfile.js` 里写着 `.mix` 的保存与解析规则。

其中 `parseMix()` 的这段决定了「什么文件会打不开」：

```js
// 逐个校验积木类型
if (Blockly.Blocks[i] && blocklyGenerator.forBlock[i]) {
    continue;
}
undefinedBlocks.push(i);   // 未定义就弹错误对话框
```

**必须同时具备「积木定义」和「代码生成器」两种注册，缺一不可。**

---

## 六、实践清单

1. 跑 `check_env.py`，拿到**安装目录**
2. 确认布局是 2.x 还是 3.x
3. 确认 `.mix` 格式版本（优先看项目已有文件）
4. 生成程序
5. 跑 `verify_mix.py`，确认所有积木类型可用
6. 在 Mixly 里打开并**编译一次**
