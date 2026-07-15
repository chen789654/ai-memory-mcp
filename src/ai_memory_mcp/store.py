"""
Memory Store - 本地 Markdown 文件存储引擎

目录结构：
  {root}/
    INDEX.md             ← 总索引
    projects/
      {project_name}/
        _overview.md     ← 项目概览
        2026-07-14.md    ← 每次对话记录
    people/
      {name}.md          ← 人物信息
"""
import os
import json
import time
from datetime import date
from pathlib import Path


def default_root() -> Path:
    """默认记忆存储路径"""
    return Path.home() / "ai-memory"


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


class MemoryStore:
    """记忆存储引擎"""

    def __init__(self, root: str | None = None):
        self.root = Path(root) if root else default_root()
        self._init_store()

    def _init_store(self) -> None:
        """初始化目录结构"""
        ensure_dir(self.root)
        ensure_dir(self.root / "projects")
        ensure_dir(self.root / "people")

        index_path = self.root / "INDEX.md"
        if not index_path.exists():
            index_path.write_text(
                f"# AI Memory Index\n\n"
                f"最后更新: {date.today()}\n\n"
                f"## 项目\n"
                f"_(暂无)_\n\n"
                f"## 人物\n"
                f"_(暂无)_\n\n",
                encoding="utf-8",
            )

    def list_projects(self) -> list[str]:
        """列出所有项目"""
        projects_dir = self.root / "projects"
        if not projects_dir.exists():
            return []
        return sorted([
            d.name for d in projects_dir.iterdir()
            if d.is_dir() and not d.name.startswith("_")
        ])

    def list_people(self) -> list[str]:
        """列出所有人物"""
        people_dir = self.root / "people"
        if not people_dir.exists():
            return []
        return sorted([
            p.stem for p in people_dir.iterdir()
            if p.suffix == ".md"
        ])

    def create_project(self, name: str, goal: str = "") -> str:
        """创建新项目"""
        project_dir = self.root / "projects" / name
        ensure_dir(project_dir)
        overview = project_dir / "_overview.md"
        if not overview.exists():
            overview.write_text(
                f"# 项目: {name}\n\n"
                f"## 目标\n{goal or '（待补充）'}\n\n"
                f"## 状态\n进行中\n\n",
                encoding="utf-8",
            )
            self._update_index()
        return f"项目 '{name}' 已创建"

    def save_memory(self, project: str, title: str, content: str, person: str = "") -> str:
        """保存一条记忆"""
        project_dir = self.root / "projects" / project
        ensure_dir(project_dir)

        # 确保 _overview.md 存在
        overview = project_dir / "_overview.md"
        if not overview.exists():
            overview.write_text(f"# 项目: {project}\n\n## 状态\n进行中\n\n", encoding="utf-8")

        today = date.today().isoformat()
        safe_title = title.replace("/", "-").replace("\\", "-")[:40]
        filename = f"{today}_{safe_title}.md"
        filepath = project_dir / filename

        entry = f"# {title}\n\n"
        entry += f"**时间**: {today}\n\n"
        if person:
            entry += f"**人物**: {person}\n\n"
        entry += f"**内容**:\n{content}\n"
        filepath.write_text(entry, encoding="utf-8")
        self._update_index()
        return f"记忆已保存到 {project}/{filename}"

    def load_context(self, project: str | None = None, max_entries: int = 5) -> str:
        """加载上下文供AI读取"""
        lines = []
        lines.append("# AI Memory Context\n")

        # 加载人物信息
        lines.append("## 人物信息\n")
        for name in self.list_people():
            person_file = self.root / "people" / f"{name}.md"
            if person_file.exists():
                text = person_file.read_text(encoding="utf-8").strip()
                lines.append(f"### {name}")
                lines.append(text[:500])  # 截断防止过长
                lines.append("")

        # 加载项目信息
        projects_to_load = [project] if project else self.list_projects()
        lines.append("## 项目信息\n")
        for p_name in projects_to_load:
            p_dir = self.root / "projects" / p_name
            overview = p_dir / "_overview.md"
            if overview.exists():
                lines.append(f"### 项目: {p_name}")
                lines.append(overview.read_text(encoding="utf-8").strip()[:300])
                lines.append("")

            # 加载最近的对话记录
            entries = sorted(p_dir.glob("*.md"), key=os.path.getmtime, reverse=True)
            entries = [e for e in entries if e.name != "_overview.md"]
            lines.append(f"#### 最近的对话 ({p_name})")
            for entry in entries[:max_entries]:
                mtime = time.strftime(
                    "%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(entry))
                )
                text = entry.read_text(encoding="utf-8").strip()
                lines.append(f"- [{mtime}] {entry.stem}")
                lines.append(f"  {text[:200]}")
                lines.append("")

        return "\n".join(lines) if lines else "(暂无记忆)"

    def search(self, query: str) -> list[dict]:
        """全文搜索"""
        results = []
        query_lower = query.lower()

        for project_dir in (self.root / "projects").iterdir():
            if not project_dir.is_dir():
                continue
            for md_file in project_dir.glob("*.md"):
                try:
                    text = md_file.read_text(encoding="utf-8")
                    if query_lower in text.lower():
                        results.append({
                            "project": project_dir.name,
                            "file": md_file.name,
                            "snippet": _extract_snippet(text, query, 100),
                            "path": str(md_file.relative_to(self.root)),
                        })
                except Exception:
                    continue

        # 也搜索 people
        for person_file in (self.root / "people").glob("*.md"):
            try:
                text = person_file.read_text(encoding="utf-8")
                if query_lower in text.lower():
                    results.append({
                        "project": "people",
                        "file": person_file.name,
                        "snippet": _extract_snippet(text, query, 100),
                        "path": str(person_file.relative_to(self.root)),
                    })
            except Exception:
                continue

        return results

    def save_person(self, name: str, info: str) -> str:
        """保存/更新人物信息"""
        filepath = self.root / "people" / f"{name}.md"
        filepath.write_text(
            f"# 人物: {name}\n\n{info}\n",
            encoding="utf-8",
        )
        self._update_index()
        return f"人物 '{name}' 已保存"

    def _update_index(self) -> None:
        """更新 INDEX.md"""
        projects = self.list_projects()
        people = self.list_people()

        lines = [
            "# AI Memory Index\n",
            f"最后更新: {date.today()}\n",
        ]

        if projects:
            lines.append("## 项目\n")
            for p in projects:
                lines.append(f"- [{p}](./projects/{p}/_overview.md)")
            lines.append("")

        if people:
            lines.append("## 人物\n")
            for ppl in people:
                lines.append(f"- [{ppl}](./people/{ppl}.md)")
            lines.append("")

        (self.root / "INDEX.md").write_text("\n".join(lines), encoding="utf-8")

    def get_status(self) -> dict:
        """获取存储状态"""
        return {
            "root": str(self.root),
            "projects": self.list_projects(),
            "people": self.list_people(),
            "total_files": sum(
                len(list((self.root / "projects" / d).glob("*.md")))
                for d in self.list_projects()
            ),
        }


def _extract_snippet(text: str, query: str, width: int = 100) -> str:
    """提取匹配位置附近的文本片段"""
    idx = text.lower().find(query.lower())
    if idx == -1:
        return text[:width]
    start = max(0, idx - width // 2)
    end = min(len(text), idx + len(query) + width // 2)
    snippet = text[start:end].replace("\n", " ")
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return snippet
