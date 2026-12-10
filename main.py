
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pathlib import Path
import psycopg2

app = FastAPI(
    title="Электронный журнал студентов",
)

BASE_DIR = Path(__file__).resolve().parent
SUBJECTS_PAGE_FILE = BASE_DIR / "subjects.html"
HTML_FILE = BASE_DIR / "index.html"
STUDENT_GROUP = "ПО 01"
STUDENTS_PAGE_FILE = BASE_DIR / "students.html"
GRADES_FILE = BASE_DIR / "grades.html"

app.mount("/static", StaticFiles(directory=BASE_DIR), name="static")

DB_NAME = "electronic journal"
DB_USER = "postgres"
DB_PASSWORD = "1905"
DB_HOST = "127.0.0.1"
DB_PORT = 5432


def get_connection():
    try:
        return psycopg2.connect(
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            host=DB_HOST,
            port=DB_PORT
        )
    except psycopg2.Error as error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка подключения к базе данных"
        )


@app.get("/", response_class=HTMLResponse)
def home():
    if not HTML_FILE.exists():
        raise HTTPException(status_code=404, detail="Файл index.html не найден")

    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, full_name, group_name
                FROM students
                ORDER BY full_name ASC
            """)
            students = cursor.fetchall()

        with open(HTML_FILE, "r", encoding="utf-8") as file:
            page = file.read()

        student_rows = ""

        for student in students:
            student_rows += f"""
                <tr>
                    <td>{student[0]}</td>
                    <td>{student[1]}</td>
                    <td>{student[2]}</td>
                </tr>
            """

        page = page.replace("STUDENTS", student_rows)

        return page

    except psycopg2.Error:
        raise HTTPException(status_code=500, detail="Ошибка получения студентов")

    finally:
        if connection:
            connection.close()


@app.get("/subjects", response_class=HTMLResponse)
def subjects_page():
    try:
        if not SUBJECTS_PAGE_FILE.exists():
            raise HTTPException(status_code=404, detail="Файл subjects.html не найден")

        return SUBJECTS_PAGE_FILE.read_text(encoding="utf-8")

    except OSError:
        raise HTTPException(status_code=500, detail="Ошибка чтения файла subjects.html")


@app.get("/api/schedule")
def get_schedule():
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    t.weekday,
                    t.lesson_number,
                    s.name
                FROM timetable AS t
                JOIN subjects AS s ON s.id = t.subject_id
                WHERE t.group_name = %s
                ORDER BY t.weekday, t.lesson_number
            """, (STUDENT_GROUP,))

            rows = cursor.fetchall()

        return [
            {
                "weekday": row[0],
                "lesson_number": row[1],
                "subject": row[2]
            }
            for row in rows
        ]

    except psycopg2.Error:
        raise HTTPException(status_code=500, detail="Ошибка получения расписания")

    finally:
        if connection:
            connection.close()


@app.get("/students", response_class=HTMLResponse)
def students_page():
    try:
        if not STUDENTS_PAGE_FILE.exists():
            raise HTTPException(status_code=404, detail="Файл students.html не найден")

        return STUDENTS_PAGE_FILE.read_text(encoding="utf-8")

    except OSError:
        raise HTTPException(status_code=500, detail="Ошибка чтения файла students.html")


@app.get("/api/students")
def get_students():
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, full_name, group_name
                FROM students
                WHERE group_name = %s
                ORDER BY full_name ASC
            """, (STUDENT_GROUP,))

            rows = cursor.fetchall()

        return [
            {"id": row[0], "full_name": row[1], "group_name": row[2]}
            for row in rows
        ]

    except psycopg2.Error:
        raise HTTPException(status_code=500, detail="Ошибка получения студентов")

    finally:
        if connection:
            connection.close()


@app.get("/grades", response_class=HTMLResponse)
def grades_page():
    try:
        if not GRADES_FILE.exists():
            raise HTTPException(status_code=404, detail="Файл grades.html не найден")

        return GRADES_FILE.read_text(encoding="utf-8")

    except OSError:
        raise HTTPException(status_code=500, detail="Ошибка чтения файла grades.html")



@app.get("/api/current-student")
def get_current_student():
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, full_name, group_name
                FROM students
                WHERE id = %s
            """, (1,))

            row = cursor.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Студент не найден"
            )

        return {
            "id": row[0],
            "full_name": row[1],
            "group_name": row[2]
        }

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка получения студента"
        )

    finally:
        if connection:
            connection.close()


@app.get("/api/grades")
def get_grades(subject_id: int = None):
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            query = """
                SELECT
                    g.id,
                    st.full_name,
                    sub.name,
                    g.grade,
                    g.graded_on
                FROM grades AS g
                JOIN students AS st ON st.id = g.student_id
                JOIN subjects AS sub ON sub.id = g.subject_id
                WHERE st.id = %s
            """

            params = [1]

            if subject_id is not None:
                query += " AND sub.id = %s"
                params.append(subject_id)

            query += " ORDER BY g.graded_on DESC"

            cursor.execute(query, params)
            rows = cursor.fetchall()

        return [
            {
                "id": row[0],
                "student": row[1],
                "subject": row[2],
                "grade": row[3],
                "date": row[4].isoformat()
            }
            for row in rows
        ]

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка получения оценок"
        )

    finally:
        if connection:
            connection.close()


@app.get("/api/subjects")
def get_subjects():
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, name
                FROM subjects
                ORDER BY id
            """)

            rows = cursor.fetchall()

        return [
            {"id": row[0], "name": row[1]}
            for row in rows
        ]

    except psycopg2.Error:
        raise HTTPException(status_code=500, detail="Ошибка получения предметов")

    finally:
        if connection:
            connection.close()


@app.get("/api/students/search")
def search_students(name: str):
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, full_name, group_name
                FROM students
                WHERE group_name = %s
                AND full_name ILIKE %s
                ORDER BY full_name
            """, (STUDENT_GROUP, "%" + name + "%"))

            rows = cursor.fetchall()

        return [
            {
                "id": row[0],
                "full_name": row[1],
                "group_name": row[2]
            }
            for row in rows
        ]

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка поиска студентов"
        )

    finally:
        if connection:
            connection.close()