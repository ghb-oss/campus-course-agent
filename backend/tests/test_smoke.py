"""冒烟测试：SQLite 临时库验证资料 RAG、Agent 降级、SSE 与 MCP 工具鉴权。

运行（在 backend/ 下）：python tests/test_smoke.py
不需要真实 LLM key；MCP server 会以子进程启动在 18001 端口。
"""

import asyncio
import os
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

_tmp = tempfile.mkdtemp(prefix="campus-smoke-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.setdefault("JWT_SECRET_KEY", "smoke-test-secret")
os.environ.setdefault("MATERIAL_DIR", f"{_tmp}/materials")
os.environ.setdefault("CHROMA_DIR", f"{_tmp}/chroma")
os.environ.setdefault("MCP_PORT", "18001")
os.environ.pop("LLM_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.course import Course  # noqa: E402
from app.models.schedule import Schedule  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.mcp_client import call_mcp_tool  # noqa: E402
from app.utils.password import hash_password  # noqa: E402


def seed() -> None:
    db = SessionLocal()
    try:
        admin = User(
            username="admin", password=hash_password("admin"), name="管理员",
            role="admin", status=1,
        )
        student = User(
            username="aaa", password=hash_password("123"), name="学生甲",
            role="student", status=1,
        )
        other = User(
            username="bbb", password=hash_password("123"), name="学生乙",
            role="student", status=1,
        )
        course = Course(name="人工智能导论", code="AI101", description="Agent 与 RAG", status=1)
        db.add_all([admin, student, other, course])
        db.commit()
        db.add(
            Schedule(
                user_id=student.id, class_date=date.today(), period="第1-2节",
                course_id=course.id, location="教学楼A101",
            )
        )
        db.commit()
    finally:
        db.close()


def login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 200, body
    return body["data"]["token"]


def main() -> None:
    seed()
    client = TestClient(app)
    admin_token = login(client, "admin", "admin")
    student_token = login(client, "aaa", "123")
    other_token = login(client, "bbb", "123")
    admin_h = {"Authorization": f"Bearer {admin_token}"}
    student_h = {"Authorization": f"Bearer {student_token}"}

    # 资料上传（管理员）+ 学生无权上传
    content = (
        "RAG 是检索增强生成：先把课程资料分块并向量化入库，"
        "提问时检索相关片段，再让大模型根据片段回答并注明出处。\n" * 3
    ).encode("utf-8")
    resp = client.post(
        "/api/materials/upload", headers=admin_h,
        files={"file": ("rag-note.md", content, "text/markdown")},
    )
    assert resp.json()["code"] == 200, resp.text
    material = resp.json()["data"]
    assert material["status"] == "indexed" and material["chunk_count"] >= 1, material
    print("upload material ok:", material["original_name"], material["chunk_count"], "chunks")

    resp = client.post(
        "/api/materials/upload", headers=student_h,
        files={"file": ("x.txt", b"hello", "text/plain")},
    )
    assert resp.json()["code"] == 403, resp.text
    print("student upload forbidden ok")

    # 资料检索带出处
    resp = client.get(
        "/api/materials/search", headers=student_h,
        params={"query": "什么是 RAG 检索增强生成", "top_k": 3},
    )
    items = resp.json()["data"]["items"]
    assert items and items[0]["material_name"] == "rag-note.md", resp.text
    print("material search ok:", items[0]["material_name"], "score", items[0].get("score"))

    # Agent 降级模式：查课表 / 存计划 / 资料问答（MCP 未启动时本地降级）
    resp = client.post(
        "/api/agent/chat", headers=student_h, json={"message": "查我的课表"}
    )
    data = resp.json()["data"]
    assert "人工智能导论" in data["answer"], data
    print("agent schedule ok, mode:", data["mode"], "tools:", data["tool_calls"])

    resp = client.post(
        "/api/agent/chat", headers=student_h,
        json={"message": "保存学习计划：今晚复习 MCP 工具调用"},
    )
    assert "已保存" in resp.json()["data"]["answer"], resp.text
    resp = client.get("/api/study-plans", headers=student_h)
    assert resp.json()["data"]["total"] >= 1, resp.text
    print("agent save study plan ok")

    resp = client.post(
        "/api/agent/chat", headers=student_h,
        json={"message": "根据资料讲讲什么是 RAG"},
    )
    data = resp.json()["data"]
    assert data["sources"], data
    print("agent rag answer ok, sources:", data["sources"])

    # SSE 流式
    with client.stream(
        "POST", "/api/agent/chat/stream", headers=student_h,
        json={"message": "我今天有什么课？"},
    ) as resp:
        text = "".join(resp.iter_text())
    assert "event: token" in text and "event: done" in text, text[:500]
    print("sse stream ok")

    # MCP server 子进程 + JWT 转发与越权拒绝
    env = dict(os.environ)
    proc = subprocess.Popen(
        [sys.executable, "mcp_server.py"], cwd=BACKEND_DIR, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        deadline = time.time() + 30
        result = None
        while time.time() < deadline:
            if proc.poll() is not None:
                raise AssertionError("MCP server exited early:\n" + (proc.stdout.read() or ""))
            try:
                result = asyncio.run(
                    call_mcp_tool(
                        "get_my_schedules", {}, f"Bearer {student_token}"
                    )
                )
                break
            except Exception:
                time.sleep(1)
        assert result and result.get("count") == 1, result
        print("mcp get_my_schedules ok:", result)

        denied = asyncio.run(call_mcp_tool("get_my_schedules", {}, None))
        assert denied.get("error"), denied
        print("mcp no-token denied ok:", denied["error"])

        other = asyncio.run(
            call_mcp_tool("get_my_schedules", {}, f"Bearer {other_token}")
        )
        assert other.get("count") == 0, other
        print("mcp cross-user isolation ok")

        saved = asyncio.run(
            call_mcp_tool(
                "save_study_plan", {"content": "明天复习 SSE"}, f"Bearer {student_token}"
            )
        )
        assert saved.get("saved") or saved.get("id"), saved
        print("mcp save_study_plan ok:", saved)

        # Agent 经 MCP 调用（server 已启动，detail 应标注 MCP）
        resp = client.post(
            "/api/agent/chat", headers=student_h, json={"message": "查我的课表"}
        )
        tools = resp.json()["data"]["tool_calls"]
        assert tools and tools[0]["detail"] == "MCP", tools
        print("agent via MCP ok:", tools)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    print("ALL SMOKE TESTS PASSED")


if __name__ == "__main__":
    main()
