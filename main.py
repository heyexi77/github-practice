from fastapi import FastAPI
app = FastAPI()
@app.get("/")
def hello():
    return {"message": "hello from my server"}
import sqlite3

@app.get("/students")
def list_students():
    conn = sqlite3.connect("students.db")
    rows = conn.execute("SELECT id, name, github, major, grade, skills FROM students").fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "github": r[2], "major": r[3], "grade": r[4], "skills": r[5]} for r in rows]

from pydantic import BaseModel

class Student(BaseModel):
    name: str
    github: str
    major: str
    grade: str
    skills: str

@app.post("/students")
def add_student(s: Student):
    conn = sqlite3.connect("students.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO students (name, github, major, grade, skills) VALUES (?, ?, ?, ?, ?)", (s.name, s.github, s.major, s.grade, s.skills))
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return {"id": new_id, "ok": True}

from fastapi import HTTPException

@app.get("/students/{sid}")
def get_student(sid: int):
    conn = sqlite3.connect("students.db")
    row = conn.execute("SELECT id, name, github, major, grade, skills FROM students WHERE id = ?", (sid,)).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="student not found")
    return {"id": row[0], "name": row[1], "github": row[2], "major": row[3], "grade": row[4], "skills": row[5]}

@app.delete("/students/{sid}")
def delete_student(sid: int):
    conn = sqlite3.connect("students.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM students WHERE id = ?", (sid,))
    deleted = cur.rowcount
    conn.commit()
    conn.close()
    if deleted == 0:
        raise HTTPException(status_code=404, detail="student not found")
    return {"ok": True}

@app.put("/students/{sid}")
def update_student(sid: int, s: Student):
    conn = sqlite3.connect("students.db")
    cur = conn.cursor()
    cur.execute("UPDATE students SET name=?, github=?, major=?, grade=?, skills=? WHERE id=?", (s.name, s.github, s.major, s.grade, s.skills, sid))
    changed = cur.rowcount
    conn.commit()
    conn.close()
    if changed == 0:
        raise HTTPException(status_code=404, detail="student not found")
    return {"ok": True}
