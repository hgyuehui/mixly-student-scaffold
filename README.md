<div align="center">

# 自然语言直接生成图形化代码skill-Mixly

**告诉你的agent引脚，功能，自动生成图形化代码，方便课堂演示和学生学习**

![版本](https://img.shields.io/badge/Skill-v2.0-176B87) ![Python](https://img.shields.io/badge/Python-3.10%2B-356392) ![Mixly](https://img.shields.io/badge/Mixly-2.0%20%7C%203.0-00897B)

[下载技能包](https://github.com/hgyuehui/mixly-student-scaffold/archive/refs/heads/main.zip) · [快速安装](#快速安装) · [查看技能规则](SKILL.md) · [反馈问题](https://github.com/hgyuehui/mixly-student-scaffold/issues/new)

</div>

## 第一个作品 · 让 Uno 闪出心跳节奏

一块 Arduino Uno 就够了。找到板上标着 **L** 的小灯，它连接到 D13，无需外接 LED。

**1．把下面的提示词发给安装了 Skill 的助手。**

```text
请用 mixly-student-scaffold 帮我做一个心跳灯。
我用 Mixly 3.0 rc0 和 Arduino Uno，只控制 D13 上的板载灯。
上电后亮 120 毫秒，灭 160 毫秒，再亮 120 毫秒，灭 1000 毫秒，
一直重复。请用可编辑的自带积木，给我 Heartbeat.mix 和对应的 Heartbeat.ino。
```

助手复述需求后，核对节奏和引脚，再回复「确认，按这个节奏生成」。

**2．打开工程，点击顶部的「混合」。** 选择 Arduino AVR → Arduino/Genuino Uno，在 Mixly 里打开 `Heartbeat.mix`。下图是实际打开后的界面，左侧的高、低电平对应右侧的 HIGH、LOW，绿色延时积木对应 `delay()`。

[![Mixly 3.0 实机截图，D13 两次短闪的积木与 Arduino 代码并排显示](examples/Heartbeat/mixly.png)](examples/Heartbeat/mixly.png)

[下载 Mixly 工程](https://github.com/hgyuehui/mixly-student-scaffold/raw/refs/heads/main/examples/Heartbeat/Heartbeat.mix) · [查看 Arduino 源码](examples/Heartbeat/Heartbeat.ino) · [下载 INO](https://github.com/hgyuehui/mixly-student-scaffold/raw/refs/heads/main/examples/Heartbeat/Heartbeat.ino) · [放大截图](examples/Heartbeat/mixly.png)

**3．试着把心跳调快。** 将最后一块绿色积木的 `1000` 改为 `500`，看看右侧最后一行延时是否变成 `delay(500);`。连接 Uno、选对串口并上传后，两次短闪之间的间隔保持不变，每组之间的停顿缩短半秒。使用 Arduino IDE 时，单独打开同名文件夹中的 `.ino` 即可。

> 本例已在 Mixly 3.0 rc0 打开并核对混合视图，配套源码通过 Arduino Uno 编译。未连接实物测试。


## 从一句课堂提问开始

> “我想让机械眼慢慢看向右边，松开按钮就回到中间。”

助手会先问清楚学生想看到的效果。例如，**转到一半就松手，机械眼要马上回头，还是先转到底？** 这个选择会改变程序在转动期间是否需要持续读取按钮。

确认主板、接线和角度范围后，助手会检查本机自带积木和已启用的用户扩展库。以舵机为例，写入角度后等待一秒，并不能保证舵机用一秒转完。助手会查看积木背后的代码，判断它能否真正控制转速。

| 你提供的内容 | 助手会怎么做 |
| --- | --- |
| 一句作品设想 | 逐步确认触发、动作和停止条件，生成可编辑的 `.mix` |
| 已有的 `.mix` | 读取积木树，保留其他功能，另存修改版 |
| Arduino 的 `.ino` | 为 Mixly 2.0 生成转换草稿，检查需要人工处理的代码 |
| 报错或运行现象 | 区分打开、生成代码、编译、上传和实物运行阶段 |

## 快速安装

需要支持本地 Skill 和文件操作的 AI 助手。完整扫描与校验需要 Python 3.10 或更高版本，并能访问目标 Mixly 安装目录。

1. [下载 ZIP](https://github.com/hgyuehui/mixly-student-scaffold/archive/refs/heads/main.zip)，解压后将含有 `SKILL.md` 的文件夹改名为 `mixly-student-scaffold`。
2. 将整个文件夹放入助手的技能目录。Windows 上可用 `%USERPROFILE%\.codex\skills\`（Codex）或 `%USERPROFILE%\.workbuddy\skills\`（WorkBuddy）。已有同名版本时先备份。
3. 重启助手或重新加载技能，打开新对话，试试下面的请求。

```text
请用 mixly-student-scaffold 帮我做一个感应小夜灯。
我用 Mixly 3.0 和 Arduino Uno，光线传感器接 A0，LED 接 D6。
天暗时亮，天亮时灭。先帮我确认还要测什么，再生成 .mix。
```

如果助手找不到 Mixly，告诉它安装目录。若使用第三方积木，也请提供扩展库所在目录。无需把技能文件夹放进 Arduino 的 libraries。

## 兼容性与验证

| 范围 | 当前验证情况 |
| --- | --- |
| Mixly 2.0 | Blink 示例已用最小测试注册表完成离线转换与静态校验 |
| Mixly 3.0 rc0 | 在 Arduino 公共目录和 AVR 目录检出 536 个候选类型。温室样例的 10 种积木均有匹配，1 项生成器重名待核实 |
| 用户扩展库 | 模拟库测试覆盖缺失、冲突等情况。真实 makerarduino 库尚未完成端到端验证 |

静态检查无法证明工程在目标设备上可运行。请在对应版本打开工程，从积木重新生成代码，保存重载并编译，最后连接硬件测试。上方心跳灯案例的验证结果仅适用于该示例。

<details>
<summary>开发者入口与离线自测</summary>

在仓库根目录运行以下命令。测试仅使用临时目录，无需连接主板。

```bash
python tests/smoke.py
```

- [积木索引与验收方法](references/catalog.md) · 按目标板和扩展目录查询定义、生成器与插槽
- [安装环境与版本差异](references/env-and-versions.md) · 定位资源目录
- [工程格式](references/mixly-format.md) · 理解 XML 与代码缓存
- [回归测试](tests/smoke.py) · 7 个索引校验场景和 1 个 Blink 转换示例

</details>

## 反馈问题

[提交 Issue](https://github.com/hgyuehui/mixly-student-scaffold/issues/new) 时请写明 Mixly 版本、主板、扩展库、预期效果和实际现象。上传样例前请移除 Wi-Fi 密码、密钥和学生个人信息。

本项目是独立的教学辅助工具，与 Mixly 官方无隶属关系。

