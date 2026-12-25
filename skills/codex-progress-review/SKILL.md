---
name: codex-progress-review
description: 显式请求 GitHub 实践增补时使用。支持一次自述、合成演示，以及在受信桌面环境中经新授权按编号选择本机近期会话。默认不读会话，不保存偏好。
---

# 实践增补匹配

默认使用自述。用户仅要求查看进度、评估产品或测试程序时不得读取真实会话。用户希望试用交互时先用[桌面流程](references/desktop.md)的 simulate 模式。真实会话需要单独许可和受信宿主，预审模式准备好公开审核材料后才能列举。无法确认权限、宿主隔离或当前对话身份时停止会话模式。禁止使用日志、数据库或记忆服务替代。手动路径不调用会话工具。

## 选择按需搜索

明确同意按通用词检索时，先按[桌面按需入口](references/desktop.md#topics)取得受限类别，再执行[需求检索与审核](../personal-tech-weekly/references/editions.md#demand)。用户直接给出选题时无需读取会话。不会自动重用旧映射。以下为独立预审模式。

## 手动自述

不把私人内容交给搜索、命令行参数、日志、文件或外部模型。

1. 离线演示可运行同级 personal-tech-weekly 的 `scripts/manual.py --demo`。用户自己在本地交互式终端可用 `--offline` 对合成池做隐藏输入，或用 `--public` 先采集公开池再隐藏输入。CLI 只输出统计，不代替审核。不可为用户拼接带自述的命令。
2. 需要实践预览时，仅在有受信本地宿主和非回显管道时按[双版操作](../personal-tech-weekly/references/editions.md)一次取得公开池。按用户的公开请求范围预先确定是否预取文档，默认关闭。不得按私人需求调整请求。先处理来源失败和清单缺失。
3. 本地 Node 宿主在内存调用 [manual.cjs](scripts/manual.cjs) 的 `match(pool, text)`。text 是一次自述，最多 4096 个 UTF-8 字节。完成后不再发起网络请求。no-material 为无材料，no-intent 为未提取到任务，no-candidates 为没有同周可用候选。counts 中 excluded、overflow、unmatched 区分同周排除、队列容量与未匹配。
4. review-pending 只表示有待审项。只用冻结材料核实，证据不足时报告缺口。对有充分依据的 draft 按双版操作填写 edit，由本地 preview 模块校验。只展示通过审核的预览，禁止归档、保存匹配列表或调整偏好。没有受信宿主时说明无法完成脚本审核。
