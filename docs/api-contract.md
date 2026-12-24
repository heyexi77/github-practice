# 从兴趣到 PR · 接口契约 v0.1

- 起草：P2 后端（郇延旭）
- 日期：2026-12-24
- 状态：**草案**。P1 / P3 / P4 / P5 看过、提完意见后冻结（里程碑 M1）。
- 来源：五人分工文档 第五节「接口约定」。

## 0. 通用约定

- 数据格式一律 JSON，UTF-8；时间一律 ISO 8601 带时区，如 `2026-12-24T12:00:00+08:00`。
- 路径前缀 `/api`。错误统一返回 `{"detail": "说明"}`：
  - `400` 参数错误（缺字段、类型不对、枚举值不认识）
  - `404` 资源不存在（学生 / 项目 / Issue / 任务 / 报告查不到）
  - `503` 外部服务不可用（GitHub API 限流、内网模型超时）
- **缺数据就写 `"pending"`，不得编造**。前端看到 `pending` 显示「待确认」。
- JSON 数组/对象在 SQLite 里以 TEXT 存，读出时反序列化（`interests`、`topics`、`labels`、`reason`、`help_records` 等）。
- 画像改动后由前端重新调 `POST /api/recommend`；任务进度写入与页面刷新分开（`PUT /api/tasks/{tid}/progress` 不会覆盖画像）。

## 1. 数据表（SQLite）

```sql
CREATE TABLE students (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  name         TEXT,
  github       TEXT,
  interests    TEXT,      -- JSON 数组：兴趣方向，如 ["web","python","docs"]
  tech_prefs   TEXT,      -- JSON 数组：技术偏好，如 ["Python","FastAPI"]
  skill_self   TEXT,      -- JSON 对象：技能自评 0~3，如 {"Python":2,"Git":1}
  contrib_type TEXT,      -- JSON 数组：期望贡献类型，"code" | "docs" | "test"
  weekly_hours REAL,      -- 每周可投入小时
  updated_at   TEXT NOT NULL
);

CREATE TABLE projects (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  repo_full_name  TEXT NOT NULL UNIQUE,   -- owner/repo
  topics          TEXT,      -- JSON 数组
  language        TEXT,
  activity        TEXT,      -- JSON 对象：{"stars":…, "pushed_at":…, "open_issues":…}
  entry_condition TEXT,      -- 入门条件，如 "会 Python 基础即可"
  synced_at       TEXT NOT NULL
);

CREATE TABLE issues (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id  INTEGER NOT NULL REFERENCES projects(id),
  number      INTEGER NOT NULL,            -- GitHub issue 号
  title       TEXT NOT NULL,
  labels      TEXT,                        -- JSON 数组
  body        TEXT,
  claim_state TEXT NOT NULL DEFAULT 'open',-- open | claimed | closed
  difficulty  TEXT,                        -- easy | medium | hard
  est_hours   REAL,
  UNIQUE(project_id, number)
);

CREATE TABLE recommendations (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id),
  issue_id   INTEGER NOT NULL REFERENCES issues(id),
  score      REAL NOT NULL,
  reason     TEXT NOT NULL,    -- JSON 数组，逐条可核查的推荐依据
  created_at TEXT NOT NULL
);

CREATE TABLE tasks (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  issue_id   INTEGER NOT NULL REFERENCES issues(id),
  student_id INTEGER NOT NULL REFERENCES students(id),
  status     TEXT NOT NULL DEFAULT 'todo',  -- todo | doing | pr_submitted | done
  progress   REAL NOT NULL DEFAULT 0,       -- 0~100
  started_at TEXT NOT NULL
);

CREATE TABLE progress (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id      INTEGER NOT NULL REFERENCES tasks(id),
  step         TEXT,            -- 当前微任务步骤（来自 P4 的 microtasks）或步骤名
  help_records TEXT,            -- JSON 数组：[{"at":"…","question":"…","answer":"…"}]
  created_at   TEXT NOT NULL
);

CREATE TABLE pr_records (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id       INTEGER NOT NULL REFERENCES tasks(id),
  pr_url        TEXT,
  changed_files TEXT,   -- JSON 数组
  ci_status     TEXT NOT NULL DEFAULT 'pending',   -- passing | failing | pending
  review_state  TEXT NOT NULL DEFAULT 'pending',   -- approved | changes_requested | review_required | pending
  checked_at    TEXT
);

CREATE TABLE growth_reports (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id   INTEGER NOT NULL REFERENCES students(id),
  period       TEXT NOT NULL,     -- 如 "2026-W01"
  content      TEXT NOT NULL,     -- JSON 或 Markdown 正文
  generated_at TEXT NOT NULL
);
```

> 说明：现有 `students` 表（name / github / major / grade / skills）是练习阶段的，按本契约扩成上面的画像字段，原有的 `name`、`github` 留下做展示用。

## 2. 枚举值

| 字段 | 取值 |
|---|---|
| `contrib_type[]` | `code` 写代码 · `docs` 写文档 · `test` 写测试 |
| `claim_state` | `open` 开放 · `claimed` 已有人认领 · `closed` 已关闭 |
| `difficulty` | `easy` · `medium` · `hard` |
| `tasks.status` | `todo` 未开始 · `doing` 进行中 · `pr_submitted` 已提 PR · `done` 完成 |
| `ci_status` | `passing` · `failing` · `pending`（缺结果 → 前端显示「待确认」） |
| `review_state` | `approved` · `changes_requested` · `review_required` · `pending` |

## 3. REST 接口（14 个）

| # | 方法 | 路径 | 说明 | 责任方 |
|---|---|---|---|---|
| 1 | POST | `/api/profile` | 创建或更新学生画像 | P2（P1 调用） |
| 2 | GET | `/api/profile/{sid}` | 读取学生画像 | P2 |
| 3 | GET | `/api/projects` | 项目列表，支持按兴趣、语言、贡献类型筛选 | P2 / P3 |
| 4 | POST | `/api/projects/sync` | 从 GitHub 同步仓库与 Issue | P5 |
| 5 | GET | `/api/issues` | Issue 列表，支持按项目、状态、难度筛选 | P5 / P2 |
| 6 | POST | `/api/recommend` | 生成推荐，返回推荐卡（含依据） | P3 |
| 7 | GET | `/api/recommend/{sid}` | 查询学生历史推荐 | P3 / P2 |
| 8 | POST | `/api/tasks` | 创建工作台任务条目 | P2 |
| 9 | PUT | `/api/tasks/{tid}/progress` | 更新任务进度与求助记录 | P1 / P2 |
| 10 | GET | `/api/tasks/{sid}` | 查询学生任务列表 | P2 |
| 11 | POST | `/api/agent/microtasks` | 将 Issue 拆成微任务 | P4 |
| 12 | POST | `/api/agent/guide` | 生成导读、分级提示与 PR 指导 | P4 |
| 13 | GET | `/api/reports/{sid}` | 生成或读取成长报告 | P4 / P2 |
| 14 | GET | `/api/github/pr/{repo}/{num}` | PR 只读检查：改动、评审、CI 状态 | P5 |

### 1) POST /api/profile
- 请求：`{ "name": "郇延旭", "github": "huanyanxu", "interests": ["web"], "tech_prefs": ["Python"], "skill_self": {"Python": 2}, "contrib_type": ["code"], "weekly_hours": 6 }`（带 `id` 就是改，不带就是建）
- 返回：`{ "id": 1, "updated_at": "…" }`
- 400：`weekly_hours < 0`、`contrib_type` 里有未知值。

### 2) GET /api/profile/{sid}
- 返回画像全字段；404：学生不存在。

### 3) GET /api/projects
- 查询参数：`?topic=python&language=Python&contrib=docs`（都可省略）
- 返回：项目数组（字段同 projects 表，JSON 字段已展开）。

### 4) POST /api/projects/sync
- 请求：`{ "repositories": ["owner/repo", ...] }`（省略则用配置里的 repositories.toml 候选库）
- 返回：`{ "synced": 12, "failed": 1, "synced_at": "…" }`
- 503：GitHub API 不可用/限流；**已同步成功的保留**，失败的列在 `failed` 里。

### 5) GET /api/issues
- 查询参数：`?project_id=3&claim_state=open&difficulty=easy`
- 返回：Issue 数组（含 `project_id`、`number`、`title`、`labels`、`claim_state`、`difficulty`、`est_hours`）。

### 6) POST /api/recommend
- 请求：`{ "student_id": 1 }`
- 返回：推荐卡数组：
  ```json
  [{"issue_id": 5, "project_id": 3, "title": "…", "repo": "owner/repo",
    "score": 0.87, "reason": ["兴趣命中: python", "难度 easy 在你能力内", "预计 2 小时 ≤ 你每周 6 小时"],
    "claim_state": "open", "est_hours": 2}]
  ```
- 规则：**每条 `reason` 必须逐条对应项目/任务特征**，能核查；`claim_state != open` 的排到后面或单独标注。
- 404：学生不存在；503：匹配服务不可用。

### 7) GET /api/recommend/{sid}
- 返回该学生历史推荐（按 `created_at` 倒序，`?limit=20`）。

### 8) POST /api/tasks
- 请求：`{ "student_id": 1, "issue_id": 5 }`
- 返回：`{ "id": 12, "status": "todo", "progress": 0 }`
- 400：重复创建同一学生同一 Issue 的任务。

### 9) PUT /api/tasks/{tid}/progress
- 请求：`{ "status": "doing", "progress": 40, "step": "搭好环境", "help_record": { "question": "uvicorn 起不来", "answer": "端口被占用，换 8001" } }`
- 返回：`{ "ok": true, "progress": 40, "status": "doing" }`
- 规则：每带一条 `help_record` 就追加一行 progress，不覆盖旧的。404：任务不存在。

### 10) GET /api/tasks/{sid}
- 返回该学生的任务列表（带 issue 标题、项目名、状态、进度、最新 step）。

### 11) POST /api/agent/microtasks
- 请求：`{ "issue_id": 5 }`
- 返回：`{ "issue_id": 5, "microtasks": [ {"step": 1, "title": "读 README 与贡献指南", "source_ref": "README.md"}, … ] }`
- 规则：**每一项必须带 `source_ref`**（仓库文件 / Issue 链接 / 贡献指南）；没有引用的不予返回。503：模型服务不可用。

### 12) POST /api/agent/guide
- 请求：`{ "task_id": 12, "kind": "hint" }`，`kind` = `hint`（分级提示）| `code_walkthrough`（代码导读）| `pr_guide`（PR 指导）
- 返回：`{ "kind": "hint", "level": 1, "content": "…", "source_ref": "…" }`
- 规则：同 11，`source_ref` 必填。

### 13) GET /api/reports/{sid}
- 查询参数：`?period=2026-W01`（省略则取当前周）
- 返回：`{ "student_id": 1, "period": "2026-W01", "content": "…", "generated_at": "…" }`
- 规则：报告里的每条结论要能指向改动/过程记录；没有的先给 `pending` 占位。

### 14) GET /api/github/pr/{repo}/{num}
- 例：`GET /api/github/pr/heyexi77/github-practice/1`
- 返回：`{ "repo": "…", "num": 1, "changed_files": ["main.py"], "ci_status": "pending", "review_state": "pending", "checked_at": "…" }`
- 规则：**任何一项拿不到就是 `"pending"`**，不得编造；GitHub 不可用且无缓存 → 503。

## 4. 待确认（给队友的三个问题）

1. P1：画像表单「技能自评」是 0~3 的等级还是 1~5 星？契约暂定 0~3。
2. P3：推荐是「项目层 + 任务层」两张卡还是每个 Issue 一张卡？契约暂按 Issue 一张卡，`project_id` 附在卡里。
3. P4：成长报告的 `content` 要 JSON 结构还是纯 Markdown？契约暂定 Markdown 字符串。
