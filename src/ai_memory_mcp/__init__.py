"""AI Memory MCP Server - 持久化记忆系统

一个基于 Model Context Protocol 的 AI 记忆服务器。
让任何 AI 客户端（Claude Desktop、OpenCode 等）拥有跨会话的持久记忆。

协议：MCP over stdio (JSON-RPC 2.0)
存储：本地 Markdown 文件
依赖：无（纯 Python 标准库）
"""
__version__ = "1.0.0"
