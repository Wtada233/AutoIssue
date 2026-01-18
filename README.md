# AutoIssue - 智能 Issue 追踪工具

AutoIssue 是一个基于 Python 和大语言模型（LLM）的辅助工具，旨在帮助开发者自动比对上游仓库的 Issues 与本地代码库的状态。它能够智能判断某个 Issue 在本地代码中是否**仍未解决**或**尚未实现**。
这个项目主要是AI辅助编写所以可能有点草台但是我做着主要是方便自己用 大家如果能帮忙优化一下那我是万分感谢。

## 核心功能

- **GitHub Issue 抓取**：自动从指定的API（我这里是github api）抓取某个项目（如 `saicaca/Fuwari`）最新的 Open Issues。
- **本地代码库扫描**：递归读取本地项目文件，支持根据扩展名过滤和忽略特定目录（如 `node_modules`）。
- **智能分析**：利用 Gemini 等大语言模型，将 Issue 描述与本地上下文进行比对，识别 Issue 的当前状态。
- **自动化输出**：将分析结果（仍存在的 Issue）保存为 `issues.json`，方便后续处理。

## 快速开始

### 1. 环境准备

确保已安装 Python 3.x，并安装必要的依赖库：

```bash
pip install requests
```

### 2. 配置

修改根目录下的 `config.json`。把我写的DEMO替换为你的配置。

**注意：请勿将包含 API Key 的配置文件提交到公共仓库。**

**坑点：本地的路径是相对于config.json的，需要注意一下相对路径解析**

### 3. 运行

通过提供的脚本直接启动：

```bash
./start.sh
```

或者使用 Python 运行：

```bash
python src/main.py
```

## 配置项说明

| 配置项 | 说明 |
| :--- | :--- |
| `upstream_repo` | 上游 GitHub 仓库名（格式：owner/repo） |
| `local_project_path` | 需要比对的本地代码库路径 |
| `api_key` | 大模型的 API Key |
| `detection_type` | 过滤 Issue 的标签类型（如 `bug`, `feature`, `all`） |
| `max_context_chars` | 发送给模型最大字符数，防止超出上下文限制 |
| `ignore_patterns` | 扫描本地代码时忽略的文件或目录模式 |
| `target_extensions` | 需要扫描的文件后缀名列表 |

还有更多可以根据仓库中的config.json来了解。
注意：ISSUE API地址中的{REPO_NAME}不是占位符。它会在运行时自动解析为你填写的上游仓库名，如果你用github，就别动。

## 许可证

[MIT License](LICENSE)
