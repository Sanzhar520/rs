from fastapi import FastAPI, HTTPException, Form, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse,RedirectResponse
from pathlib import Path
from html import escape
from pwdlib import PasswordHash
from dotenv import load_dotenv
from starlette.middleware.sessions import SessionMiddleware
import psycopg2
import os
load_dotenv()

app = FastAPI(title="Электронный журнал студентов")

password_hash = PasswordHash.recommended()

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET")
)

BASE_DIR = Path(__file__).resolve().parent
SUBJECTS_PAGE_FILE = BASE_DIR / "subjects.html"
HTML_FILE = BASE_DIR / "index.html"
STUDENT_GROUP = "ПО 01"
STUDENTS_PAGE_FILE = BASE_DIR / "students.html"
GRADES_FILE = BASE_DIR / "grades.html"
LOGIN_FILE = BASE_DIR / "login.html"
REGISTER_FILE = BASE_DIR / "register.html"

app.mount("/static", StaticFiles(directory=BASE_DIR), name="static")


def get_connection():
    try:
        return psycopg2.connect(
            dbname=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT", "5432")
        )
    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка подключения к базе данных"
        )
    
@app.get("/cabinet", response_class=HTMLResponse)
def cabinet(request: Request):
    student_id = request.session.get("student_id")

    if not student_id:
         return RedirectResponse(
            url="/register",
            status_code=303
        )

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT full_name, group_name
                FROM students
                WHERE id = %s
            """, (student_id,))

            student = cursor.fetchone()

        if student is None:
            request.session.clear()
            raise HTTPException(
                status_code=404,
                detail="Студент не найден"
            )

        page = (BASE_DIR / "cabinet.html").read_text(encoding="utf-8")

        page = page.replace(
            "STUDENT_NAME",
            escape(student[0])
        )

        page = page.replace(
            "STUDENT_GROUP",
            escape(student[1])
        )

        return page

    finally:
        conn.close()


@app.post("/logout")
def logout(request: Request):
    request.session.clear()

    return RedirectResponse(
        url="/login",
        status_code=303
    )

@app.get("/register")
def register_page():
    return FileResponse(REGISTER_FILE)


@app.post("/register")
def register(
    request: Request,
    full_name: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...)
):
    full_name = full_name.strip()
    username = username.strip()

    if not full_name or not username:
        raise HTTPException(
            status_code=400,
            detail="Заполните все поля"
        )

    if password != confirm_password:
        raise HTTPException(
            status_code=400,
            detail="Пароли не совпадают"
        )

    if len(password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Пароль должен содержать минимум 8 символов"
        )

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id
                FROM students
                WHERE LOWER(TRIM(full_name)) = LOWER(TRIM(%s))
                """,
                (full_name,)
            )

            students_found = cursor.fetchall()

            if len(students_found) == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Студент не найден"
                )

            if len(students_found) > 1:
                raise HTTPException(
                    status_code=400,
                    detail="Найдено несколько студентов с таким ФИО"
                )

            student_id = students_found[0][0]

            cursor.execute(
                """
                SELECT id
                FROM users
                WHERE student_id = %s OR username = %s
                """,
                (student_id, username)
            )

            if cursor.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail="Аккаунт или логин уже существует"
                )

            hashed_password = password_hash.hash(password)

            cursor.execute(
                """
                INSERT INTO users
                (student_id, username, password_hash)
                VALUES (%s, %s, %s)
                """,
                (student_id, username, hashed_password)
            )

        conn.commit()

        request.session["student_id"] = student_id

        return RedirectResponse(
            url="/cabinet",
            status_code=303
        )

    except HTTPException:
        conn.rollback()
        raise

    except psycopg2.Error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="Ошибка регистрации"
        )

    finally:
        conn.close()

@app.get("/login")
def login_page():
    return FileResponse(LOGIN_FILE)


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...)
):
    username = username.strip()

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT student_id, password_hash
                FROM users
                WHERE username = %s
                """,
                (username,)
            )

            account = cursor.fetchone()

    finally:
        conn.close()

    if not account or not password_hash.verify(password, account[1]):
     page = LOGIN_FILE.read_text(encoding="utf-8")

    page = page.replace(
        "</form>",
        '<p class="error-message">Неверный логин или пароль</p></form>'
    )

    return HTMLResponse(
        content=page,
        status_code=401
    )

    request.session["student_id"] = account[0]

    return RedirectResponse(
        url="/",
        status_code=303
    )

@app.get("/login")
def login_page():
    return FileResponse(BASE_DIR / "login.html")

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    student_id = request.session.get("student_id")

    if not student_id:
        return RedirectResponse(url="/login", status_code=303)

    if not HTML_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="Файл index.html не найден"
        )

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

            cursor.execute("""
                SELECT full_name
                FROM students
                WHERE id = %s
            """, (student_id,))

            current_student = cursor.fetchone()

        if current_student is None:
            request.session.clear()
            return RedirectResponse(url="/login", status_code=303)

        with open(HTML_FILE, "r", encoding="utf-8") as file:
            page = file.read()

        student_rows = ""

        for student in students:
            student_rows += f"""
                <tr>
                    <td>{student[0]}</td>
                    <td>{escape(student[1])}</td>
                    <td>{escape(student[2])}</td>
                </tr>
            """

        page = page.replace("STUDENTS", student_rows)

        page = page.replace(
            "STUDENT_NAME",
            escape(current_student[0])
        )

        return page

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка получения студентов"
        )

    finally:
        if connection:
            connection.close()


@app.get("/subjects", response_class=HTMLResponse)
def subjects_page():
    connection = None

    try:
        if not SUBJECTS_PAGE_FILE.exists():
            raise HTTPException(
                status_code=404,
                detail="Файл subjects.html не найден"
            )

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

            lessons = cursor.fetchall()

        page = SUBJECTS_PAGE_FILE.read_text(encoding="utf-8")

        day_names = {
            1: "Понедельник",
            2: "Вторник",
            3: "Среда",
            4: "Четверг",
            5: "Пятница"
        }

        schedule_rows = ""

        for day_number, day_name in day_names.items():
            day_lessons = [
                lesson for lesson in lessons
                if lesson[0] == day_number
            ]

            if day_lessons:
                schedule_rows += f"""
                    <section class="day-card">
                        <h3>{day_name}</h3>
                        <table>
                            <thead>
                                <tr>
                                    <th>№ урока</th>
                                    <th>Предмет</th>
                                </tr>
                            </thead>
                            <tbody>
                """

                for lesson in day_lessons:
                    schedule_rows += f"""
                        <tr>
                            <td>{lesson[1]}</td>
                            <td>{escape(lesson[2])}</td>
                        </tr>
                    """

                schedule_rows += """
                            </tbody>
                        </table>
                    </section>
                """

        if not lessons:
            schedule_rows = """
                <p class="empty-message">
                    Расписание пока не заполнено
                </p>
            """

        page = page.replace("SCHEDULE_ROWS", schedule_rows)

        return page

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка получения расписания"
        )

    except OSError:
        raise HTTPException(
            status_code=500,
            detail="Ошибка чтения файла subjects.html"
        )

    finally:
        if connection:
            connection.close()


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
def students_page(name: str = ""):
    connection = None

    try:
        if not STUDENTS_PAGE_FILE.exists():
            raise HTTPException(
                status_code=404,
                detail="Файл students.html не найден"
            )

        connection = get_connection()

        with connection.cursor() as cursor:
            if name.strip():
                cursor.execute("""
                    SELECT id, full_name, group_name
                    FROM students
                    WHERE group_name = %s
                    AND full_name ILIKE %s
                    ORDER BY full_name
                """, (STUDENT_GROUP, "%" + name.strip() + "%"))
            else:
                cursor.execute("""
                    SELECT id, full_name, group_name
                    FROM students
                    WHERE group_name = %s
                    ORDER BY full_name
                """, (STUDENT_GROUP,))

            students = cursor.fetchall()

        page = STUDENTS_PAGE_FILE.read_text(encoding="utf-8")

        student_rows = ""

        if students:
            for number, student in enumerate(students, start=1):
                student_rows += f"""
                    <tr>
                        <td>{number}</td>
                        <td>{student[1]}</td>
                        <td>{student[2]}</td>
                    </tr>
                """
        else:
            student_rows = """
                <tr>
                    <td colspan="3">Студенты не найдены</td>
                </tr>
            """

        page = page.replace("STUDENTS", student_rows)

        return page

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка получения студентов"
        )

    finally:
        if connection:
            connection.close()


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
def grades_page(request: Request, subject_id: str = None):
    student_id = request.session.get("student_id")

    if subject_id == "":
        subject_id = None
    elif subject_id is not None:
        try:
            subject_id = int(subject_id)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Некорректный ID предмета"
            )

    if not student_id:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    connection = None

    try:
        if not GRADES_FILE.exists():
            raise HTTPException(
                status_code=404,
                detail="Файл grades.html не найден"
            )

        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, full_name, group_name
                FROM students
                WHERE id = %s
            """, (student_id,))

            student = cursor.fetchone()

            if student is None:
                raise HTTPException(
                    status_code=404,
                    detail="Студент не найден"
                )

            cursor.execute("""
                SELECT id, name
                FROM subjects
                ORDER BY name
            """)

            subjects = cursor.fetchall()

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

            params = [student_id]

            if subject_id is not None:
                query += " AND sub.id = %s"
                params.append(subject_id)

            query += " ORDER BY g.graded_on DESC"

            cursor.execute(query, params)
            grades = cursor.fetchall()

        page = GRADES_FILE.read_text(encoding="utf-8")

        page = page.replace("STUDENT_NAME", escape(student[1]))
        page = page.replace("STUDENT_GROUP", escape(student[2]))

        subject_options = ""

        for subject in subjects:
            selected = "selected" if subject_id == subject[0] else ""

            subject_options += f"""
                <option value="{subject[0]}" {selected}>
                    {escape(subject[1])}
                </option>
            """

        page = page.replace("SUBJECT_OPTIONS", subject_options)

        grade_rows = ""

        if grades:
            for grade in grades:
                grade_rows += f"""
                    <tr>
                        <td>{grade[0]}</td>
                        <td>{escape(grade[1])}</td>
                        <td>{escape(grade[2])}</td>
                        <td>{grade[3]}</td>
                        <td>{grade[4]}</td>
                    </tr>
                """
        else:
            grade_rows = """
                <tr>
                    <td colspan="5">Оценок пока нет</td>
                </tr>
            """

        page = page.replace("GRADES", grade_rows)

        return page

    except psycopg2.Error:
        raise HTTPException(
            status_code=500,
            detail="Ошибка получения оценок"
        )

    finally:
        if connection:
            connection.close()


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