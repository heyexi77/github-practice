"""从兴趣到 PR · 后端（P2）

按 docs/api-contract.md v0.1 实现 P2 负责的接口：
  POST /api/profile
  GET  /api/profile/{sid}
  GET  /api/projects
  GET  /api/issues
  POST /api/tasks
  PUT  /api/tasks/{tid}/progress
  GET  /api/tasks/{sid}
  GET  /api/recommend/{sid}
  GET  /api/reports/{sid}

P3/P4/P5 负责的接口（POST /api/recommend、/api/agent/*、/api/projects/sync、
/api/github/pr/{repo}/{num}）等他们那边接。
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import db

TZ = timezone(timedelta(hours=8))

CONTRIB_TYPES = {"code", "docs", "test"}
TASK_STATUS = {"todo", "doing", "pr_submitted", "done"}
CLAIM_STATES = {"open", "claimed", "closed"}
DIFFICULTIES = {"easy", "medium", "hard"}
# 项目按「贡献类型」筛：看它下面的 Issue 有没有对应标签
CONTRIB_LABELS = {
    "docs": {"documentation", "docs", "doc"},
    "test": {"test", "tests", "testing"},
    "code": {"good first issue", "help wanted", "bug", "enhancement"},
}

app = FastAPI(title="从兴趣到 PR · 后端", version="0.1.0")
db.init_db()


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def load(text, default):
    if text is None or text == "":
        return default
    try:
        return json.loads(text)
    except ValueError:
        return default


@app.exception_handler(RequestValidationError)
async def on_validation_error(request, exc):
    errs = exc.errors() or [{}]
    first = errs[0]
    where = ".".join(str(x) for x in first.get("loc", [])[1:]) or "body"
    return JSONResponse(status_code=400, content={"detail": f"参数错误：{where} {first.get('msg', '')}"})


class ProfileIn(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None
    github: Optional[str] = None
    interests: list[str] = []
    tech_prefs: list[str] = []
    skill_self: dict[str, int] = {}
    contrib_type: list[str] = []
    weekly_hours: float = Field(0, ge=0)


class TaskIn(BaseModel):
    student_id: int
    issue_id: int


class HelpRecord(BaseModel):
    question: str
    answer: str = ""


class ProgressIn(BaseModel):
    status: Optional[str] = None
    progress: Optional[float] = Field(None, ge=0, le=100)
    step: Optional[str] = None
    help_record: Optional[HelpRecord] = None


def profile_json(r) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "github": r["github"],
        "interests": load(r["interests"], []),
        "tech_prefs": load(r["tech_prefs"], []),
        "skill_self": load(r["skill_self"], {}),
        "contrib_type": load(r["contrib_type"], []),
        "weekly_hours": r["weekly_hours"],
        "updated_at": r["updated_at"],
    }


def project_json(r) -> dict:
    return {
        "id": r["id"],
        "repo_full_name": r["repo_full_name"],
        "topics": load(r["topics"], []),
        "language": r["language"],
        "activity": load(r["activity"], {}),
        "entry_condition": r["entry_condition"],
        "synced_at": r["synced_at"],
    }


def issue_json(r) -> dict:
    return {
        "id": r["id"],
        "project_id": r["project_id"],
        "number": r["number"],
        "title": r["title"],
        "labels": load(r["labels"], []),
        "body": r["body"],
        "claim_state": r["claim_state"],
        "difficulty": r["difficulty"],
        "est_hours": r["est_hours"],
    }


@app.get("/")
def hello():
    return {"message": "hello from my server", "docs": "/docs", "contract": "docs/api-contract.md"}


# ---------- 1) POST /api/profile  2) GET /api/profile/{sid} ----------

@app.post("/api/profile")
def upsert_profile(p: ProfileIn):
    bad = [c for c in p.contrib_type if c not in CONTRIB_TYPES]
    if bad:
        raise HTTPException(400, f"contrib_type 不认识：{bad}")
    for k, v in p.skill_self.items():
        if not 0 <= v <= 3:
            raise HTTPException(400, f"skill_self[{k}] 要在 0~3 之间")
    ts = now_iso()
    conn = db.get_conn()
    try:
        fields = (
            p.name,
            p.github,
            json.dumps(p.interests, ensure_ascii=False),
            json.dumps(p.tech_prefs, ensure_ascii=False),
            json.dumps(p.skill_self, ensure_ascii=False),
            json.dumps(p.contrib_type, ensure_ascii=False),
            p.weekly_hours,
        )
        if p.id is not None:
            cur = conn.execute(
                "UPDATE students SET name=?, github=?, interests=?, tech_prefs=?, skill_self=?, "
                "contrib_type=?, weekly_hours=?, updated_at=? WHERE id=?",
                fields + (ts, p.id),
            )
            if cur.rowcount == 0:
                raise HTTPException(404, "student not found")
            sid = p.id
        else:
            cur = conn.execute(
                "INSERT INTO students (name, github, interests, tech_prefs, skill_self, contrib_type, weekly_hours, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                fields + (ts,),
            )
            sid = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return {"id": sid, "updated_at": ts}


@app.get("/api/profile/{sid}")
def get_profile(sid: int):
    conn = db.get_conn()
    try:
        row = conn.execute("SELECT * FROM students WHERE id = ?", (sid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(404, "student not found")
    return profile_json(row)


# ---------- 3) GET /api/projects ----------

@app.get("/api/projects")
def list_projects(topic: Optional[str] = None, language: Optional[str] = None, contrib: Optional[str] = None):
    if contrib is not None and contrib not in CONTRIB_TYPES:
        raise HTTPException(400, f"contrib 只能是 {sorted(CONTRIB_TYPES)}")
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT * FROM projects ORDER BY id").fetchall()
        labels_by_project: dict[int, set] = {}
        for r in conn.execute("SELECT project_id, labels FROM issues"):
            labels_by_project.setdefault(r["project_id"], set()).update(
                str(x).lower() for x in load(r["labels"], [])
            )
    finally:
        conn.close()
    out = []
    for r in rows:
        item = project_json(r)
        if topic and topic.lower() not in [str(t).lower() for t in item["topics"]]:
            continue
        if language and (item["language"] or "").lower() != language.lower():
            continue
        if contrib and not (labels_by_project.get(r["id"], set()) & CONTRIB_LABELS[contrib]):
            continue
        out.append(item)
    return out


# ---------- 5) GET /api/issues ----------

@app.get("/api/issues")
def list_issues(project_id: Optional[int] = None, claim_state: Optional[str] = None, difficulty: Optional[str] = None):
    if claim_state is not None and claim_state not in CLAIM_STATES:
        raise HTTPException(400, f"claim_state 只能是 {sorted(CLAIM_STATES)}")
    if difficulty is not None and difficulty not in DIFFICULTIES:
        raise HTTPException(400, f"difficulty 只能是 {sorted(DIFFICULTIES)}")
    sql = "SELECT * FROM issues WHERE 1=1"
    args: list = []
    if project_id is not None:
        sql += " AND project_id = ?"
        args.append(project_id)
    if claim_state is not None:
        sql += " AND claim_state = ?"
        args.append(claim_state)
    if difficulty is not None:
        sql += " AND difficulty = ?"
        args.append(difficulty)
    sql += " ORDER BY id"
    conn = db.get_conn()
    try:
        rows = conn.execute(sql, args).fetchall()
    finally:
        conn.close()
    return [issue_json(r) for r in rows]


# ---------- 8) POST /api/tasks  9) PUT /api/tasks/{tid}/progress  10) GET /api/tasks/{sid} ----------

@app.post("/api/tasks")
def create_task(t: TaskIn):
    conn = db.get_conn()
    try:
        if conn.execute("SELECT 1 FROM students WHERE id = ?", (t.student_id,)).fetchone() is None:
            raise HTTPException(404, "student not found")
        if conn.execute("SELECT 1 FROM issues WHERE id = ?", (t.issue_id,)).fetchone() is None:
            raise HTTPException(404, "issue not found")
        dup = conn.execute(
            "SELECT 1 FROM tasks WHERE student_id = ? AND issue_id = ?", (t.student_id, t.issue_id)
        ).fetchone()
        if dup is not None:
            raise HTTPException(400, "这个学生已经有这个 Issue 的任务了")
        cur = conn.execute(
            "INSERT INTO tasks (issue_id, student_id, status, progress, started_at) VALUES (?, ?, ?, ?, ?)",
            (t.issue_id, t.student_id, "todo", 0, now_iso()),
        )
        conn.commit()
        tid = cur.lastrowid
    finally:
        conn.close()
    return {"id": tid, "status": "todo", "progress": 0}


@app.put("/api/tasks/{tid}/progress")
def update_progress(tid: int, p: ProgressIn):
    conn = db.get_conn()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
        if row is None:
            raise HTTPException(404, "task not found")
        status = p.status if p.status is not None else row["status"]
        if status not in TASK_STATUS:
            raise HTTPException(400, f"status 只能是 {sorted(TASK_STATUS)}")
        prog = row["progress"] if p.progress is None else p.progress
        conn.execute("UPDATE tasks SET status = ?, progress = ? WHERE id = ?", (status, prog, tid))
        if p.step is not None or p.help_record is not None:
            records = [p.help_record.model_dump()] if p.help_record is not None else []
            conn.execute(
                "INSERT INTO progress (task_id, step, help_records, created_at) VALUES (?, ?, ?, ?)",
                (tid, p.step, json.dumps(records, ensure_ascii=False), now_iso()),
            )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "progress": prog, "status": status}


@app.get("/api/tasks/{sid}")
def list_tasks(sid: int):
    conn = db.get_conn()
    try:
        if conn.execute("SELECT 1 FROM students WHERE id = ?", (sid,)).fetchone() is None:
            raise HTTPException(404, "student not found")
        rows = conn.execute(
            "SELECT t.id, t.issue_id, t.student_id, t.status, t.progress, t.started_at, "
            "       i.title AS issue_title, i.number AS issue_number, p.repo_full_name AS repo "
            "FROM tasks t "
            "LEFT JOIN issues i ON i.id = t.issue_id "
            "LEFT JOIN projects p ON p.id = i.project_id "
            "WHERE t.student_id = ? ORDER BY t.id",
            (sid,),
        ).fetchall()
        out = []
        for r in rows:
            last = conn.execute(
                "SELECT step FROM progress WHERE task_id = ? ORDER BY id DESC LIMIT 1", (r["id"],)
            ).fetchone()
            out.append(
                {
                    "id": r["id"],
                    "issue_id": r["issue_id"],
                    "issue_title": r["issue_title"],
                    "issue_number": r["issue_number"],
                    "repo": r["repo"],
                    "status": r["status"],
                    "progress": r["progress"],
                    "step": last["step"] if last is not None else None,
                    "started_at": r["started_at"],
                }
            )
    finally:
        conn.close()
    return out


# ---------- 7) GET /api/recommend/{sid} ----------

@app.get("/api/recommend/{sid}")
def recommend_history(sid: int, limit: int = 20):
    if limit < 1 or limit > 200:
        raise HTTPException(400, "limit 要在 1~200 之间")
    conn = db.get_conn()
    try:
        if conn.execute("SELECT 1 FROM students WHERE id = ?", (sid,)).fetchone() is None:
            raise HTTPException(404, "student not found")
        rows = conn.execute(
            "SELECT r.id, r.issue_id, r.score, r.reason, r.created_at, i.title AS title "
            "FROM recommendations r LEFT JOIN issues i ON i.id = r.issue_id "
            "WHERE r.student_id = ? ORDER BY r.created_at DESC, r.id DESC LIMIT ?",
            (sid, limit),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": r["id"],
            "issue_id": r["issue_id"],
            "title": r["title"],
            "score": r["score"],
            "reason": load(r["reason"], []),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


# ---------- 13) GET /api/reports/{sid} ----------

def current_period() -> str:
    y, w, _ = datetime.now(TZ).isocalendar()
    return f"{y}-W{w:02d}"


@app.get("/api/reports/{sid}")
def get_report(sid: int, period: Optional[str] = None):
    period = period or current_period()
    conn = db.get_conn()
    try:
        stu = conn.execute("SELECT * FROM students WHERE id = ?", (sid,)).fetchone()
        if stu is None:
            raise HTTPException(404, "student not found")
        row = conn.execute(
            "SELECT * FROM growth_reports WHERE student_id = ? AND period = ? ORDER BY id DESC LIMIT 1",
            (sid, period),
        ).fetchone()
        if row is not None:
            return {
                "student_id": sid,
                "period": row["period"],
                "content": row["content"],
                "generated_at": row["generated_at"],
            }
        tasks = conn.execute(
            "SELECT t.status, t.progress, i.title FROM tasks t LEFT JOIN issues i ON i.id = t.issue_id "
            "WHERE t.student_id = ? ORDER BY t.id",
            (sid,),
        ).fetchall()
        by_status: dict[str, int] = {}
        for t in tasks:
            by_status[t["status"]] = by_status.get(t["status"], 0) + 1
        lines = [f"## {stu['name'] or '学生'} · {period}", ""]
        lines.append(f"- 任务总数：{len(tasks)}（" + "，".join(f"{k} {v}" for k, v in by_status.items()) + "）" if tasks else "- 任务总数：0（还没有认领任务）")
        for t in tasks:
            lines.append(f"- {t['title'] or '（Issue 已被删）'}：{t['status']}，进度 {t['progress']:.0f}%")
        content = "\n".join(lines)
        ts = now_iso()
        conn.execute(
            "INSERT INTO growth_reports (student_id, period, content, generated_at) VALUES (?, ?, ?, ?)",
            (sid, period, content, ts),
        )
        conn.commit()
    finally:
        conn.close()
    return {"student_id": sid, "period": period, "content": content, "generated_at": ts}
