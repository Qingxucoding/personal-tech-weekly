# 来源及许可

本项目自有代码采用 [MIT](LICENSE)，Copyright (c) 2026 Personal Tech Weekly contributors。

| 参考项目（固定版本） | 参考范围 | 保留的上游许可 |
|---|---|---|
| [ayixiayi/github-picks-skill](https://github.com/ayixiayi/github-picks-skill/tree/08866a3b125257bdf1bd945bc4a552c831b49ab4) | GitHub 检索周报流程和旧历史数据格式 | [MIT · 2026 ayixiayi](LICENSE.github-picks) |
| [Dianel555/DSkills](https://github.com/Dianel555/DSkills/tree/fa935e64b3aa9ebb5fea7b9d65f4d00cf5fd0796/skills/github-trending-analyzer) | 周榜来源与周期口径 | [MIT · 2025 Dianel555](LICENSE.DSkills) |

scripts/search_public.py 与 scripts/fetch_trending.py 是项目早期在这两个 Skill 旁新增的本地采集脚本。上述提交不含这两个 Python 文件。已改为在本包内按相对路径调用，免装原 Skill。未打包上游的数据管理器、HTML 工具、配置、模板、示例用户数据或 Skill 指令。

运行依赖为用户环境中的 Python 标准库和可选 Node.js 内置模块。没有捆绑解释器、第三方库、模型、真实仓库 README 或周报历史。公开请求返回的内容仍受各原始来源的许可和使用条件约束，项目许可不覆盖这些内容。
