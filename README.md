<div align="center">

# Mixly 学生编程助手

**把学生说出的想法，变成能打开、能修改的米思齐积木工程。**

![版本](https://img.shields.io/badge/Skill-v2.0-176B87) ![Python](https://img.shields.io/badge/Python-3.10%2B-356392) ![Mixly](https://img.shields.io/badge/Mixly-2.0%20%7C%203.0-00897B)

[下载技能包](https://github.com/hgyuehui/mixly-student-scaffold/archive/refs/heads/main.zip) · [快速安装](#快速安装) · [查看技能规则](SKILL.md) · [反馈问题](https://github.com/hgyuehui/mixly-student-scaffold/issues/new)

</div>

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

静态检查无法证明工程在目标设备上可运行。请在对应版本打开工程，从积木重新生成代码，保存重载并编译，最后连接硬件测试。当前未完成完整的图形界面和实物验证。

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
