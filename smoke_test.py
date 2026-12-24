"""冒烟测试：对着跑起来的服务（http://127.0.0.1:8017）把 P2 的接口都走一遍。

数据库用 APP_DB=smoke.db（见 be-v2-1224.ps1），测试完删掉。
"""
import json
import sqlite3
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8017"
DB = "smoke.db"
results = []


def call(method, path, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def check(name, cond, extra=""):
    results.append((bool(cond), name, extra))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))


# --- 画像 ---
s, body = call("POST", "/api/profile", {
    "name": "郇延旭", "github": "huanyanxu", "interests": ["python", "web"],
    "tech_prefs": ["Python", "FastAPI"], "skill_self": {"Python": 2, "Git": 1},
    "contrib_type": ["code", "docs"], "weekly_hours": 6,
})
check("POST /api/profile 新建", s == 200 and body.get("id") == 1, body)
sid = body.get("id", 1)

s, body = call("GET", "/api/profile/%d" % sid)
check("GET /api/profile/1", s == 200 and body.get("name") == "郇延旭" and body.get("interests") == ["python", "web"], body)

s, body = call("POST", "/api/profile", {"id": sid, "name": "郇延旭", "github": "huanyanxu", "weekly_hours": 10, "contrib_type": ["docs"]})
check("POST /api/profile 修改", s == 200 and body.get("id") == sid, body)
s, body = call("GET", "/api/profile/%d" % sid)
check("修改生效", s == 200 and body.get("weekly_hours") == 10 and body.get("contrib_type") == ["docs"], body)

s, body = call("POST", "/api/profile", {"name": "x", "contrib_type": ["nope"]})
check("contrib_type 非法 → 400", s == 400, body)
s, body = call("POST", "/api/profile", {"name": "x", "skill_self": {"Python": 9}})
check("skill_self 超范围 → 400", s == 400, body)
s, body = call("POST", "/api/profile", {"id": 999, "name": "x"})
check("改不存在的画像 → 404", s == 404, body)
s, body = call("GET", "/api/profile/999")
check("查不存在的画像 → 404", s == 404, body)

# --- 塞两个项目 / 三个 Issue（P5 的 sync 还没接，直接写库）---
conn = sqlite3.connect(DB)
conn.execute(
    "INSERT INTO projects (repo_full_name, topics, language, activity, entry_condition, synced_at) VALUES (?,?,?,?,?,?)",
    ("octocat/hello-world", json.dumps(["python", "beginner"]), "Python", json.dumps({"stars": 100}), "会 Python 基础", "2026-12-24T12:00:00+08:00"),
)
conn.execute(
    "INSERT INTO projects (repo_full_name, topics, language, activity, entry_condition, synced_at) VALUES (?,?,?,?,?,?)",
    ("foo/bar-js", json.dumps(["javascript", "cli"]), "JavaScript", json.dumps({"stars": 20}), "会 JS", "2026-12-24T12:00:00+08:00"),
)
conn.execute("INSERT INTO issues (project_id, number, title, labels, body, claim_state, difficulty, est_hours) VALUES (1, 11, '把 README 的例子改对', ?, '...', 'open', 'easy', 1.5)", (json.dumps(["documentation", "good first issue"]),))
conn.execute("INSERT INTO issues (project_id, number, title, labels, body, claim_state, difficulty, est_hours) VALUES (1, 12, '给 parse 函数加单测', ?, '...', 'claimed', 'medium', 3)", (json.dumps(["test", "help wanted"]),))
conn.execute("INSERT INTO issues (project_id, number, title, labels, body, claim_state, difficulty, est_hours) VALUES (2, 7, '命令行参数报错', ?, '...', 'open', 'hard', 6)", (json.dumps(["bug"]),))
conn.commit()
conn.close()

s, body = call("GET", "/api/projects")
check("GET /api/projects 全部", s == 200 and len(body) == 2, body)
s, body = call("GET", "/api/projects?language=Python")
check("projects 按语言筛", s == 200 and len(body) == 1 and body[0]["repo_full_name"] == "octocat/hello-world", body)
s, body = call("GET", "/api/projects?topic=javascript")
check("projects 按兴趣筛", s == 200 and len(body) == 1 and body[0]["repo_full_name"] == "foo/bar-js", body)
s, body = call("GET", "/api/projects?contrib=docs")
check("projects 按贡献类型筛", s == 200 and len(body) == 1 and body[0]["repo_full_name"] == "octocat/hello-world", body)
s, body = call("GET", "/api/projects?contrib=bad")
check("contrib 非法 → 400", s == 400, body)

s, body = call("GET", "/api/issues")
check("GET /api/issues", s == 200 and len(body) == 3, len(body))
s, body = call("GET", "/api/issues?project_id=1&claim_state=open")
check("issues 按项目+状态筛", s == 200 and len(body) == 1 and body[0]["number"] == 11, body)
s, body = call("GET", "/api/issues?difficulty=medium")
check("issues 按难度筛", s == 200 and len(body) == 1 and body[0]["number"] == 12, body)
s, body = call("GET", "/api/issues?claim_state=xx")
check("claim_state 非法 → 400", s == 400, body)

# --- 任务 & 进度 ---
s, body = call("POST", "/api/tasks", {"student_id": sid, "issue_id": 1})
check("POST /api/tasks", s == 200 and body.get("id") == 1 and body.get("status") == "todo", body)
tid = body.get("id", 1)
s, body = call("POST", "/api/tasks", {"student_id": sid, "issue_id": 1})
check("重复任务 → 400", s == 400, body)
s, body = call("POST", "/api/tasks", {"student_id": sid, "issue_id": 999})
check("Issue 不存在 → 404", s == 404, body)

s, body = call("PUT", "/api/tasks/%d/progress" % tid, {"status": "doing", "progress": 40, "step": "搭好环境", "help_record": {"question": "uvicorn 起不来", "answer": "端口被占用，换 8001"}})
check("PUT 进度", s == 200 and body.get("progress") == 40 and body.get("status") == "doing", body)
s, body = call("PUT", "/api/tasks/%d/progress" % tid, {"status": "pr_submitted", "progress": 90, "step": "提交了 PR"})
check("PUT 二次更新", s == 200 and body.get("status") == "pr_submitted" and body.get("progress") == 90, body)
s, body = call("PUT", "/api/tasks/%d/progress" % tid, {"status": "乱写"})
check("status 非法 → 400", s == 400, body)
s, body = call("PUT", "/api/tasks/999/progress", {"progress": 10})
check("任务不存在 → 404", s == 404, body)

s, body = call("GET", "/api/tasks/%d" % sid)
ok = s == 200 and len(body) == 1 and body[0]["status"] == "pr_submitted" and body[0]["step"] == "提交了 PR" and body[0]["repo"] == "octocat/hello-world"
check("GET /api/tasks/{sid}", ok, body)

# 进度留痕两条
conn = sqlite3.connect(DB)
n = conn.execute("SELECT COUNT(*) FROM progress WHERE task_id = ?", (tid,)).fetchone()[0]
conn.close()
check("progress 留痕 2 条", n == 2, n)

# --- 推荐历史（现在是空的）---
s, body = call("GET", "/api/recommend/%d" % sid)
check("GET /api/recommend/{sid} 空", s == 200 and body == [], body)

# --- 成长报告 ---
s, body = call("GET", "/api/reports/%d" % sid)
check("GET /api/reports/{sid}", s == 200 and "把 README 的例子改对" in body.get("content", ""), body)
s, body2 = call("GET", "/api/reports/%d" % sid)
check("报告第二次读同一条", s == 200 and body2.get("generated_at") == body.get("generated_at"), body2.get("generated_at"))
s, body = call("GET", "/api/reports/999")
check("报告 404", s == 404, body)

# --- 参数校验走 400 ---
s, body = call("POST", "/api/profile", {"weekly_hours": -1})
check("weekly_hours<0 → 400", s == 400, body)

fails = [r for r in results if not r[0]]
print("---")
print("TOTAL %d, PASS %d, FAIL %d" % (len(results), len(results) - len(fails), len(fails)))
sys.exit(1 if fails else 0)
