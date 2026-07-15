"""
MCP Server - AI Memory 持久化记忆系统

使用 Model Context Protocol over stdio 提供 AI 记忆服务。
任何支持 MCP 的客户端都可以通过此服务器读写持久化记忆。

协议：JSON-RPC 2.0 over stdio
"""
import sys
import json
import traceback
from .store import MemoryStore, default_root

# ─── JSON-RPC helpers ───────────────────────────────────────────

def rpc_error(id, code, message):
    return {"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": message}}

def rpc_result(id, result):
    return {"jsonrpc": "2.0", "id": id, "result": result}

def rpc_notification(method, params=None):
    return {"jsonrpc": "2.0", "method": method, "params": params or {}}


# ─── MCP Server ─────────────────────────────────────────────────

class MemoryMCPServer:
    """MCP Server for AI Persistent Memory"""

    def __init__(self, root=None):
        self.store = MemoryStore(root)
        self.server_info = {
            "name": "ai-memory-mcp",
            "version": "1.0.0",
        }
        self.client_capabilities = {}

    def handle_request(self, msg: dict) -> dict | None:
        """处理一个 JSON-RPC 请求，返回响应或 None（对于 notifications）"""
        method = msg.get("method", "")
        msg_id = msg.get("id")
        params = msg.get("params", {})

        # ── 连接生命周期 ──

        if method == "initialize":
            return self._handle_initialize(msg_id, params)

        if method == "notifications/initialized":
            return None  # no response for notifications

        # ── 工具 ──

        if method == "tools/list":
            return rpc_result(msg_id, self._list_tools())

        if method == "tools/call":
            return self._handle_tool_call(msg_id, params)

        # ── 资源 ──

        if method == "resources/list":
            return rpc_result(msg_id, self._list_resources())

        if method == "resources/read":
            return self._handle_resource_read(msg_id, params)

        # ── Prompts ──

        if method == "prompts/list":
            return rpc_result(msg_id, {"prompts": []})

        if method == "prompts/get":
            return rpc_error(msg_id, -32601, "Prompt not found")

        return rpc_error(msg_id, -32601, f"Method not found: {method}")

    # ── Initialize ──

    def _handle_initialize(self, msg_id, params):
        self.client_capabilities = params.get("capabilities", {})
        return rpc_result(msg_id, {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {},
                "resources": {},
                "prompts": {},
            },
            "serverInfo": self.server_info,
        })

    # ── Tools ──

    def _list_tools(self):
        return {
            "tools": [
                {
                    "name": "memory_init",
                    "description": "初始化 AI 记忆系统。第一次使用前必须运行。会创建默认的记忆存储目录 (~/ai-memory/)",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "自定义存储路径（可选，默认 ~/ai-memory/）",
                            }
                        },
                    },
                },
                {
                    "name": "memory_save",
                    "description": "保存当前对话到记忆。指定项目名和内容摘要，系统会自动按日期归档。",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "project": {
                                "type": "string",
                                "description": "项目名称（如：工作助手、论文研究、个人知识库）",
                            },
                            "title": {
                                "type": "string",
                                "description": "对话标题/主题",
                            },
                            "content": {
                                "type": "string",
                                "description": "对话内容摘要（AI 自动总结）",
                            },
                            "person": {
                                "type": "string",
                                "description": "相关人物（可选）",
                            },
                        },
                        "required": ["project", "title", "content"],
                    },
                },
                {
                    "name": "memory_load",
                    "description": "读取所有记忆上下文。AI 调用此工具来「回忆」用户是谁、之前聊过什么。建议在每次对话开始时调用。",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "project": {
                                "type": "string",
                                "description": "指定项目名称（可选，不指定则加载全部）",
                            },
                            "max_entries": {
                                "type": "number",
                                "description": "每个项目最多读取几条最近对话（默认 5）",
                            },
                        },
                    },
                },
                {
                    "name": "memory_search",
                    "description": "全文搜索历史记忆。用关键词查找之前聊过的任何内容。",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "搜索关键词",
                            },
                        },
                        "required": ["query"],
                    },
                },
                {
                    "name": "memory_save_person",
                    "description": "保存用户的人物信息（背景、偏好、习惯等）。AI 每次对话开始时通过 memory_load 读取这些信息。",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "人物名称",
                            },
                            "info": {
                                "type": "string",
                                "description": "人物详细描述（背景、偏好、习惯等）",
                            },
                        },
                        "required": ["name", "info"],
                    },
                },
                {
                    "name": "memory_status",
                    "description": "查看记忆系统状态：存储路径、项目数、人物数、文件总数。",
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                    },
                },
            ]
        }

    def _handle_tool_call(self, msg_id, params):
        name = params.get("name", "")
        args = params.get("arguments", {})

        try:
            if name == "memory_init":
                path = args.get("path", str(default_root()))
                self.store = MemoryStore(path)
                return rpc_result(msg_id, {
                    "content": [{
                        "type": "text",
                        "text": f"✅ 记忆系统已初始化\n存储路径: {self.store.root}\n项目目录: {self.store.root / 'projects'}\n人物目录: {self.store.root / 'people'}",
                    }]
                })

            elif name == "memory_save":
                project = args.get("project", "default")
                title = args.get("title", "未命名")
                content = args.get("content", "")
                person = args.get("person", "")
                result = self.store.save_memory(project, title, content, person)
                return rpc_result(msg_id, {
                    "content": [{"type": "text", "text": result}]
                })

            elif name == "memory_load":
                project = args.get("project")
                max_entries = args.get("max_entries", 5)
                context = self.store.load_context(project, max_entries)
                return rpc_result(msg_id, {
                    "content": [{"type": "text", "text": context}]
                })

            elif name == "memory_search":
                query = args.get("query", "")
                results = self.store.search(query)
                if not results:
                    text = f"未找到与 '{query}' 相关的记忆。"
                else:
                    lines = [f"找到 {len(results)} 条相关记忆：\n"]
                    for r in results[:10]:
                        lines.append(f"📁 {r['project']}/{r['file']}")
                        lines.append(f"   {r['snippet']}\n")
                    text = "\n".join(lines)

                return rpc_result(msg_id, {
                    "content": [{"type": "text", "text": text}]
                })

            elif name == "memory_save_person":
                name = args.get("name", "")
                info = args.get("info", "")
                result = self.store.save_person(name, info)
                return rpc_result(msg_id, {
                    "content": [{"type": "text", "text": result}]
                })

            elif name == "memory_status":
                status = self.store.get_status()
                text = (
                    f"📊 记忆系统状态\n"
                    f"存储路径: {status['root']}\n"
                    f"项目数: {len(status['projects'])}\n"
                    f"人物数: {len(status['people'])}\n"
                    f"文件总数: {status['total_files']}\n"
                )
                if status["projects"]:
                    text += f"\n项目列表:\n" + "\n".join(f"  - {p}" for p in status["projects"])
                if status["people"]:
                    text += f"\n人物列表:\n" + "\n".join(f"  - {p}" for p in status["people"])
                return rpc_result(msg_id, {
                    "content": [{"type": "text", "text": text}]
                })

            else:
                return rpc_error(msg_id, -32601, f"Unknown tool: {name}")

        except Exception as e:
            return rpc_error(msg_id, -32603, f"Tool execution error: {str(e)}\n{traceback.format_exc()}")

    # ── Resources ──

    def _list_resources(self):
        projects = self.store.list_projects()
        people = self.store.list_people()

        resources = [
            {
                "uri": "memory://status",
                "name": "记忆系统状态",
                "description": "记忆系统的整体状态和统计",
                "mimeType": "text/plain",
            },
            {
                "uri": "memory://projects",
                "name": "项目列表",
                "description": "所有项目的概览",
                "mimeType": "text/plain",
            },
            {
                "uri": "memory://people",
                "name": "人物列表",
                "description": "所有人物的概览",
                "mimeType": "text/plain",
            },
        ]

        for p in projects:
            resources.append({
                "uri": f"memory://project/{p}",
                "name": f"项目: {p}",
                "description": f"'{p}' 项目的详细信息和最近对话",
                "mimeType": "text/markdown",
            })

        for ppl in people:
            resources.append({
                "uri": f"memory://person/{ppl}",
                "name": f"人物: {ppl}",
                "description": f"'{ppl}' 的人物信息",
                "mimeType": "text/markdown",
            })

        return {"resources": resources}

    def _handle_resource_read(self, msg_id, params):
        uri = params.get("uri", "")

        try:
            if uri == "memory://status":
                status = self.store.get_status()
                return rpc_result(msg_id, {
                    "contents": [{
                        "uri": uri,
                        "mimeType": "text/plain",
                        "text": json.dumps(status, ensure_ascii=False, indent=2),
                    }]
                })

            elif uri == "memory://projects":
                projects = self.store.list_projects()
                return rpc_result(msg_id, {
                    "contents": [{
                        "uri": uri,
                        "mimeType": "text/plain",
                        "text": "\n".join(projects) if projects else "(暂无项目)",
                    }]
                })

            elif uri == "memory://people":
                people = self.store.list_people()
                return rpc_result(msg_id, {
                    "contents": [{
                        "uri": uri,
                        "mimeType": "text/plain",
                        "text": "\n".join(people) if people else "(暂无人物)",
                    }]
                })

            elif uri.startswith("memory://project/"):
                name = uri[len("memory://project/"):]
                context = self.store.load_context(name)
                return rpc_result(msg_id, {
                    "contents": [{
                        "uri": uri,
                        "mimeType": "text/markdown",
                        "text": context,
                    }]
                })

            elif uri.startswith("memory://person/"):
                name = uri[len("memory://person/"):]
                person_path = self.store.root / "people" / f"{name}.md"
                if person_path.exists():
                    text = person_path.read_text(encoding="utf-8")
                else:
                    text = f"(人物 '{name}' 不存在)"
                return rpc_result(msg_id, {
                    "contents": [{
                        "uri": uri,
                        "mimeType": "text/markdown",
                        "text": text,
                    }]
                })

            else:
                return rpc_error(msg_id, -32602, f"Resource not found: {uri}")

        except Exception as e:
            return rpc_error(msg_id, -32603, f"Resource read error: {e}")


# ── Main Loop ───────────────────────────────────────────────────

def main():
    """MCP Server 主循环：从 stdin 读取 JSON-RPC 请求，处理，写入 stdout"""
    # Windows 下强制 UTF-8 编码，确保中文字符和 emoji 正常输出
    if sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = open(sys.stdout.fileno(), mode="w", encoding="utf-8", buffering=1)
    if sys.stdin.encoding.lower() != "utf-8":
        sys.stdin = open(sys.stdin.fileno(), mode="r", encoding="utf-8", buffering=1)

    server = MemoryMCPServer()

    # 标记我们应该写入 stderr 的日志（不干扰 stdout 上的 MCP 协议）
    log = lambda msg: sys.stderr.write(f"[memory-mcp] {msg}\n") or sys.stderr.flush()

    log("AI Memory MCP Server 启动")
    log(f"默认存储路径: {default_root()}")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            log(f"JSON 解析错误: {e}")
            continue

        log(f"收到: {msg.get('method', '?')} id={msg.get('id', '?')}")

        try:
            response = server.handle_request(msg)
            if response is not None:
                output = json.dumps(response, ensure_ascii=False)
                sys.stdout.write(output + "\n")
                sys.stdout.flush()
        except Exception as e:
            log(f"处理错误: {e}")
            error_resp = rpc_error(
                msg.get("id"),
                -32603,
                f"Internal error: {str(e)}",
            )
            sys.stdout.write(json.dumps(error_resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
