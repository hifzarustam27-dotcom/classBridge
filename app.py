import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

import streamlit as st
from openai import OpenAI

# ----------------------------
# ClassBridge - MVP
# ----------------------------
st.set_page_config(
    page_title="ClassBridge | Academy Manager",
    page_icon="🎓",
    layout="wide",
)

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("CLASSBRIDGE_DB_PATH", str(APP_DIR / "classbridge.db")))


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                class_name TEXT NOT NULL,
                guardian_name TEXT,
                guardian_phone TEXT,
                monthly_fee REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                attendance_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Present', 'Absent', 'Late', 'Leave')),
                UNIQUE(student_id, attendance_date),
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS fees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                amount REAL NOT NULL CHECK(amount >= 0),
                fee_month TEXT NOT NULL,
                payment_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Paid', 'Pending')),
                notes TEXT,
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS homework (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                class_name TEXT NOT NULL,
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                due_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                assessment TEXT NOT NULL,
                marks_obtained REAL NOT NULL,
                total_marks REAL NOT NULL,
                assessment_date TEXT NOT NULL,
                remarks TEXT,
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            );
            """
        )


def query_all(sql, params=()):
    with get_connection() as conn:
        return conn.execute(sql, params).fetchall()


def execute(sql, params=()):
    with get_connection() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid


def get_students():
    return query_all("SELECT * FROM students ORDER BY name COLLATE NOCASE")


def student_label(student):
    return f"{student['name']} — {student['class_name']} (ID {student['id']})"


def ask_grok(system_prompt, user_prompt):
    """Call xAI's OpenAI-compatible chat completions API."""
    api_key = None
    try:
        api_key = st.secrets.get("XAI_API_KEY")
    except Exception:
        api_key = None

    api_key = api_key or os.getenv("XAI_API_KEY")
    if not api_key:
        raise ValueError(
            "Grok API key is missing. Add XAI_API_KEY to Streamlit Secrets "
            "or set it as an environment variable."
        )

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.x.ai/v1",
        timeout=45.0,
    )
    response = client.chat.completions.create(
        model="grok-4.7",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.4,
    )
    return response.choices[0].message.content or "Grok returned an empty response."


init_db()

# ----------------------------
# Sidebar navigation
# ----------------------------
st.sidebar.title("🎓 ClassBridge")
st.sidebar.caption("Academy communication & operations")
page = st.sidebar.radio(
    "Navigate",
    [
        "Dashboard",
        "Students",
        "Attendance",
        "Fees",
        "Homework",
        "Student Progress",
        "Grok AI Assistant",
    ],
)
st.sidebar.divider()
st.sidebar.caption("MVP v1.0 • Single-academy prototype")

st.title("🎓 ClassBridge")
st.caption("A simple operations workspace for small academies.")

students = get_students()
student_count = len(students)

# ----------------------------
# Dashboard
# ----------------------------
if page == "Dashboard":
    today = date.today().isoformat()
    present_today = query_all(
        "SELECT COUNT(*) AS total FROM attendance WHERE attendance_date=? AND status='Present'",
        (today,),
    )[0]["total"]
    absent_today = query_all(
        "SELECT COUNT(*) AS total FROM attendance WHERE attendance_date=? AND status='Absent'",
        (today,),
    )[0]["total"]
    pending_fees = query_all(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM fees WHERE status='Pending'"
    )[0]["total"]
    paid_fees = query_all(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM fees WHERE status='Paid'"
    )[0]["total"]

    st.subheader("Academy overview")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Registered students", student_count)
    c2.metric("Present today", present_today)
    c3.metric("Absent today", absent_today)
    c4.metric("Pending fee amount", f"PKR {pending_fees:,.0f}")

    st.subheader("Fee snapshot")
    f1, f2 = st.columns(2)
    f1.metric("Fees recorded as paid", f"PKR {paid_fees:,.0f}")
    f2.metric("Fees still pending", f"PKR {pending_fees:,.0f}")

    st.info(
        "Getting started: add students first, then record attendance, fees, "
        "homework and assessment results from the sidebar."
    )

    st.subheader("Recently added students")
    if students:
        st.dataframe(
            [
                {
                    "Student ID": s["id"],
                    "Student": s["name"],
                    "Class": s["class_name"],
                    "Guardian": s["guardian_name"] or "",
                    "Monthly fee (PKR)": s["monthly_fee"],
                }
                for s in students[:10]
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.write("No students added yet.")

# ----------------------------
# Students
# ----------------------------
elif page == "Students":
    st.subheader("Student management")
    with st.form("add_student_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        name = col1.text_input("Student full name *")
        class_name = col2.text_input("Class / batch *", placeholder="e.g. Grade 8 / Matric")
        col3, col4 = st.columns(2)
        guardian = col3.text_input("Parent / guardian name")
        phone = col4.text_input("Parent phone number")
        monthly_fee = st.number_input("Monthly fee (PKR)", min_value=0.0, step=500.0)
        submitted = st.form_submit_button("Add student", type="primary")

        if submitted:
            if not name.strip() or not class_name.strip():
                st.error("Student name and class/batch are required.")
            else:
                execute(
                    """INSERT INTO students
                    (name, class_name, guardian_name, guardian_phone, monthly_fee, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        name.strip(),
                        class_name.strip(),
                        guardian.strip(),
                        phone.strip(),
                        float(monthly_fee),
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
                st.success(f"{name.strip()} has been added.")
                st.rerun()

    st.divider()
    st.subheader("Student directory")
    search = st.text_input("Search by student name or class")
    if search.strip():
        rows = query_all(
            """SELECT * FROM students
            WHERE name LIKE ? OR class_name LIKE ?
            ORDER BY name COLLATE NOCASE""",
            (f"%{search.strip()}%", f"%{search.strip()}%"),
        )
    else:
        rows = students

    if rows:
        st.dataframe(
            [
                {
                    "ID": s["id"],
                    "Student": s["name"],
                    "Class": s["class_name"],
                    "Guardian": s["guardian_name"] or "",
                    "Phone": s["guardian_phone"] or "",
                    "Monthly fee (PKR)": s["monthly_fee"],
                }
                for s in rows
            ],
            use_container_width=True,
            hide_index=True,
        )
        with st.expander("Remove a student"):
            st.warning("Removing a student also removes their attendance, fee and progress records.")
            remove_id = st.selectbox(
                "Select student ID to remove",
                options=[s["id"] for s in rows],
            )
            if st.button("Delete selected student", type="secondary"):
                execute("DELETE FROM students WHERE id=?", (int(remove_id),))
                st.success("Student and linked records deleted.")
                st.rerun()
    else:
        st.write("No matching students found.")

# ----------------------------
# Attendance
# ----------------------------
elif page == "Attendance":
    st.subheader("Daily attendance")
    if not students:
        st.warning("Add students before recording attendance.")
    else:
        chosen_date = st.date_input("Attendance date", value=date.today())
        chosen_class = st.selectbox(
            "Filter by class",
            options=["All classes"] + sorted({s["class_name"] for s in students}),
        )
        class_students = [
            s for s in students
            if chosen_class == "All classes" or s["class_name"] == chosen_class
        ]
        with st.form("attendance_form"):
            attendance_values = {}
            for s in class_students:
                attendance_values[s["id"]] = st.selectbox(
                    student_label(s),
                    ["Present", "Absent", "Late", "Leave"],
                    key=f"attendance_{s['id']}_{chosen_date.isoformat()}",
                )
            save_attendance = st.form_submit_button("Save attendance", type="primary")

        if save_attendance:
            with get_connection() as conn:
                for sid, status in attendance_values.items():
                    conn.execute(
                        """INSERT INTO attendance (student_id, attendance_date, status)
                        VALUES (?, ?, ?)
                        ON CONFLICT(student_id, attendance_date)
                        DO UPDATE SET status=excluded.status""",
                        (sid, chosen_date.isoformat(), status),
                    )
            st.success("Attendance saved.")
            st.rerun()

        st.divider()
        st.subheader("Attendance records")
        records = query_all(
            """SELECT a.attendance_date, s.name, s.class_name, a.status
            FROM attendance a JOIN students s ON s.id=a.student_id
            WHERE a.attendance_date=?
            ORDER BY s.class_name, s.name""",
            (chosen_date.isoformat(),),
        )
        if records:
            st.dataframe(
                [dict(r) for r in records],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No attendance saved for this date yet.")

# ----------------------------
# Fees
# ----------------------------
elif page == "Fees":
    st.subheader("Fee management")
    if not students:
        st.warning("Add students before recording fees.")
    else:
        student_map = {student_label(s): s for s in students}
        with st.form("fee_form", clear_on_submit=True):
            selected_label = st.selectbox("Student", list(student_map.keys()))
            fee_amount = st.number_input("Amount (PKR)", min_value=0.0, step=500.0)
            fee_month = st.text_input("Fee month", value=date.today().strftime("%B %Y"))
            payment_date = st.date_input("Payment / record date", value=date.today())
            fee_status = st.selectbox("Status", ["Paid", "Pending"])
            fee_notes = st.text_input("Notes (optional)")
            save_fee = st.form_submit_button("Save fee record", type="primary")

            if save_fee:
                selected_student = student_map[selected_label]
                if fee_amount <= 0:
                    st.error("Enter an amount greater than zero.")
                elif not fee_month.strip():
                    st.error("Enter the fee month.")
                else:
                    execute(
                        """INSERT INTO fees
                        (student_id, amount, fee_month, payment_date, status, notes)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            selected_student["id"],
                            float(fee_amount),
                            fee_month.strip(),
                            payment_date.isoformat(),
                            fee_status,
                            fee_notes.strip(),
                        ),
                    )
                    st.success("Fee record saved.")
                    st.rerun()

    st.divider()
    fee_rows = query_all(
        """SELECT f.id, s.name AS student, s.class_name, f.amount,
        f.fee_month, f.payment_date, f.status, f.notes
        FROM fees f JOIN students s ON s.id=f.student_id
        ORDER BY f.id DESC"""
    )
    if fee_rows:
        st.dataframe([dict(r) for r in fee_rows], use_container_width=True, hide_index=True)
        pending_total = sum(float(r["amount"]) for r in fee_rows if r["status"] == "Pending")
        st.metric("Total pending in recorded fee entries", f"PKR {pending_total:,.0f}")
        pending_records = [r for r in fee_rows if r["status"] == "Pending"]
        if pending_records:
            with st.expander("Mark a pending fee as paid"):
                selected_fee = st.selectbox(
                    "Pending fee record",
                    options=[r["id"] for r in pending_records],
                    format_func=lambda fid: next(
                        f"Record {r['id']} — {r['student']} — PKR {r['amount']:,.0f}"
                        for r in pending_records if r["id"] == fid
                    ),
                )
                paid_on = st.date_input("Paid on", value=date.today(), key="paid_on")
                if st.button("Confirm payment"):
                    execute(
                        "UPDATE fees SET status='Paid', payment_date=? WHERE id=?",
                        (paid_on.isoformat(), int(selected_fee)),
                    )
                    st.success("Fee marked as paid.")
                    st.rerun()
    else:
        st.caption("No fee records yet.")

# ----------------------------
# Homework
# ----------------------------
elif page == "Homework":
    st.subheader("Homework and assignments")
    class_names = sorted({s["class_name"] for s in students})
    with st.form("homework_form", clear_on_submit=True):
        if class_names:
            hw_class = st.selectbox("Class / batch", class_names)
        else:
            hw_class = st.text_input("Class / batch")
        subject = st.text_input("Subject")
        description = st.text_area("Homework instructions")
        due_date = st.date_input("Due date", value=date.today())
        save_homework = st.form_submit_button("Publish homework", type="primary")

        if save_homework:
            if not hw_class.strip() or not subject.strip() or not description.strip():
                st.error("Class, subject and homework instructions are required.")
            else:
                execute(
                    """INSERT INTO homework
                    (class_name, subject, description, due_date, created_at)
                    VALUES (?, ?, ?, ?, ?)""",
                    (
                        hw_class.strip(),
                        subject.strip(),
                        description.strip(),
                        due_date.isoformat(),
                        datetime.now().isoformat(timespec="seconds"),
                    ),
                )
                st.success("Homework saved.")
                st.rerun()

    st.divider()
    homework_rows = query_all("SELECT * FROM homework ORDER BY due_date DESC, id DESC")
    if homework_rows:
        for hw in homework_rows:
            with st.container(border=True):
                st.markdown(f"**{hw['subject']} — {hw['class_name']}**")
                st.write(hw["description"])
                st.caption(f"Due: {hw['due_date']}")
    else:
        st.caption("No homework published yet.")

# ----------------------------
# Student progress
# ----------------------------
elif page == "Student Progress":
    st.subheader("Student academic progress")
    if not students:
        st.warning("Add students before entering assessment results.")
    else:
        student_map = {student_label(s): s for s in students}
        with st.form("progress_form", clear_on_submit=True):
            selected_label = st.selectbox("Student", list(student_map.keys()))
            subject = st.text_input("Subject")
            assessment = st.text_input("Assessment name", placeholder="e.g. Monthly test")
            col1, col2 = st.columns(2)
            obtained = col1.number_input("Marks obtained", min_value=0.0, step=1.0)
            total = col2.number_input("Total marks", min_value=1.0, value=100.0, step=1.0)
            assessment_date = st.date_input("Assessment date", value=date.today())
            remarks = st.text_area("Teacher remarks (optional)")
            save_progress = st.form_submit_button("Save result", type="primary")

            if save_progress:
                selected_student = student_map[selected_label]
                if not subject.strip() or not assessment.strip():
                    st.error("Subject and assessment name are required.")
                elif obtained > total:
                    st.error("Marks obtained cannot be greater than total marks.")
                else:
                    execute(
                        """INSERT INTO progress
                        (student_id, subject, assessment, marks_obtained,
                        total_marks, assessment_date, remarks)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            selected_student["id"],
                            subject.strip(),
                            assessment.strip(),
                            float(obtained),
                            float(total),
                            assessment_date.isoformat(),
                            remarks.strip(),
                        ),
                    )
                    st.success("Student result saved.")
                    st.rerun()

        st.divider()
        progress_rows = query_all(
            """SELECT p.id, s.name AS student, s.class_name, p.subject,
            p.assessment, p.marks_obtained, p.total_marks,
            p.assessment_date, p.remarks
            FROM progress p JOIN students s ON s.id=p.student_id
            ORDER BY p.assessment_date DESC, p.id DESC"""
        )
        if progress_rows:
            display_rows = []
            for r in progress_rows:
                percentage = (r["marks_obtained"] / r["total_marks"]) * 100
                display_rows.append({
                    "Student": r["student"],
                    "Class": r["class_name"],
                    "Subject": r["subject"],
                    "Assessment": r["assessment"],
                    "Marks": f"{r['marks_obtained']:g}/{r['total_marks']:g}",
                    "Percentage": f"{percentage:.1f}%",
                    "Date": r["assessment_date"],
                    "Remarks": r["remarks"] or "",
                })
            st.dataframe(display_rows, use_container_width=True, hide_index=True)
        else:
            st.caption("No assessment results entered yet.")

# ----------------------------
# Grok AI assistant
# ----------------------------
elif page == "Grok AI Assistant":
    st.subheader("Grok AI assistant")
    st.write(
        "Generate a parent-message draft or summarize academic information. "
        "Review every AI-generated message before sharing it."
    )
    task = st.selectbox(
        "What would you like Grok to help with?",
        [
            "Draft a parent message",
            "Summarize a student's progress",
            "Suggest ways to support a struggling student",
            "Create a weekly academy update",
        ],
    )
    context = st.text_area(
        "Enter the relevant details",
        placeholder="Example: Grade 7 mathematics test average was 62%. Students struggled with fractions.",
        height=150,
    )
    language = st.selectbox("Output language", ["English", "Urdu", "Simple English"])
    if st.button("Generate with Grok", type="primary"):
        if not context.strip():
            st.warning("Please enter some details first.")
        else:
            task_instructions = {
                "Draft a parent message": "Write a polite, concise message to a parent or guardian. Do not claim it has been sent.",
                "Summarize a student's progress": "Create a balanced, constructive student progress summary. Do not invent marks or facts.",
                "Suggest ways to support a struggling student": "Suggest practical, age-appropriate teaching and learning support strategies. Do not diagnose the student.",
                "Create a weekly academy update": "Create a clear weekly academy update for parents using only the supplied facts.",
            }
            system_prompt = (
                "You are an assistant for a small educational academy. "
                "Be respectful, clear, practical and privacy-conscious. "
                "Never invent student data. Avoid unnecessary sensitive information. "
                f"Write in {language}."
            )
            user_prompt = (
                f"Task: {task_instructions[task]}\n\n"
                f"Academy-provided information:\n{context}\n\n"
                "Return a ready-to-review draft. Clearly label it as a draft."
            )
            with st.spinner("Grok is preparing your response..."):
                try:
                    result = ask_grok(system_prompt, user_prompt)
                    st.markdown("### AI-generated draft")
                    st.write(result)
                    st.caption("Review for accuracy and tone before sharing. This app does not send WhatsApp messages.")
                except Exception as exc:
                    st.error(f"Grok request failed: {exc}")

st.sidebar.divider()
st.sidebar.caption("Privacy reminder: use fictional data while testing. Do not enter sensitive student information into an AI prompt.")
