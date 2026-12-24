import sqlite3
conn = sqlite3.connect("students.db")
cur = conn.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS students (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, github TEXT, major TEXT, grade TEXT, skills TEXT)")
cur.execute("INSERT INTO students (name, github, major, grade, skills) VALUES (?, ?, ?, ?, ?)", ("郇延旭", "huanyanxu", "软件工程", "大一", "Python, Git"))
conn.commit()
for row in cur.execute("SELECT * FROM students"):
    print(row)
conn.close()
