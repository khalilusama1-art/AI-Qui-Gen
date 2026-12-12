"""AI Quiz Generator - Streamlit UI + free Groq model (openai/gpt-oss-120b).

Data (quizzes, scores, theme, passing mark) is saved in data.json.
All calculations are done in plain Python, never by the AI:
    percentage      = correct answers / total questions * 100
    correct needed  = passing mark % * total questions, rounded UP
    result          = PASS if correct answers >= correct needed, else FAIL
"""

import json
import os
from datetime import datetime

import streamlit as st
from groq import Groq

DATA_FILE = "data.json"
MODEL = "openai/gpt-oss-120b"  # free Groq model
ACCENT = "#2563eb"


# ---------- Saving and loading ----------
def load_data():
    data = {}
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    data.setdefault("theme", "Light")
    data.setdefault("pass_mark", 60)  # last used passing mark (%)
    data.setdefault("quizzes", [])
    return data


def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(st.session_state.data, f, indent=2, ensure_ascii=False)


# ---------- Calculations (simple and exact) ----------
def required_correct(total, pass_mark):
    """Correct answers needed to pass: pass_mark% of total, rounded up."""
    return -(-pass_mark * total // 100)  # integer ceiling, no rounding errors


def percent(correct, total):
    return round(correct / total * 100, 1)


def attempt_passed(quiz, attempt):
    if "passed" in attempt:
        return attempt["passed"]
    return attempt["percent"] >= quiz.get("pass_mark", 60)  # older saved attempts


# ---------- AI quiz generation ----------
def generate_quiz(topic, level, count):
    client = Groq(api_key=st.secrets["GROQ_API_KEY"])
    prompt = (
        f"Create {count} multiple-choice questions about '{topic}' "
        f"for a {level} audience. Each question has exactly 4 options and one "
        "correct answer. Reply ONLY with JSON in this format: "
        '{"questions": [{"question": "...", "options": ["A", "B", "C", "D"], '
        '"answer_index": 0, "explanation": "one short sentence"}]} '
        "where answer_index is 0 to 3."
    )
    reply = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.5,
    )
    questions = json.loads(reply.choices[0].message.content)["questions"]

    clean = []  # keep only well-formed questions
    for q in questions:
        if (
            isinstance(q.get("options"), list)
            and len(q["options"]) == 4
            and q.get("answer_index") in (0, 1, 2, 3)
        ):
            clean.append(q)
    if not clean:
        raise ValueError("The AI returned no usable questions.")
    return clean


# ---------- Look and feel ----------
def apply_style(theme):
    if theme == "Dark":
        bg, side, text, card, border, muted = (
            "#0b1220", "#111a2e", "#f1f5f9", "#16213a", "#2a3957", "#94a3b8",
        )
    else:
        bg, side, text, card, border, muted = (
            "#f4f6fb", "#ffffff", "#0f172a", "#ffffff", "#d8dfec", "#64748b",
        )
    st.markdown(
        f"""
        <style>
        .stApp, [data-testid="stHeader"] {{ background-color: {bg}; color: {text}; }}
        [data-testid="stSidebar"] {{ background-color: {side}; }}
        .stApp p, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3,
        .stApp li, .stApp div[data-testid="stMarkdownContainer"] {{ color: {text}; }}
        .stApp small, .stApp [data-testid="stCaptionContainer"] {{ color: {muted}; }}

        .hero {{
            background: linear-gradient(135deg, {ACCENT}, #7c3aed);
            border-radius: 18px; padding: 26px 30px; margin-bottom: 22px;
        }}
        .hero h1, .hero p {{ color: #ffffff !important; margin: 0; }}
        .hero p {{ opacity: 0.9; margin-top: 6px; font-size: 1.05rem; }}

        [data-testid="stMetric"] {{
            background-color: {card}; border: 1px solid {border};
            border-radius: 14px; padding: 16px 18px;
        }}
        [data-testid="stMetricLabel"] p {{ color: {muted} !important; font-weight: 600; }}
        [data-testid="stMetricValue"] {{ color: {text}; font-weight: 700; }}

        input, textarea, div[data-baseweb="select"] > div {{
            background-color: {card} !important; color: {text} !important;
            border-color: {border} !important; border-radius: 10px !important;
        }}
        .stButton > button, .stFormSubmitButton > button,
        .stDownloadButton > button {{
            width: 100%; height: 3.4rem; font-size: 1.15rem; font-weight: 600;
            border-radius: 12px; border: 2px solid {border};
            background-color: {card}; color: {text};
        }}
        .stButton > button:hover, .stFormSubmitButton > button:hover,
        .stDownloadButton > button:hover {{
            border-color: {ACCENT}; color: {ACCENT};
        }}

        .result {{
            border-radius: 16px; padding: 22px 26px; margin: 14px 0;
            color: #ffffff; text-align: center;
        }}
        .result h2, .result p {{ color: #ffffff !important; margin: 4px 0; }}
        .pass {{ background: linear-gradient(135deg, #16a34a, #22c55e); }}
        .fail {{ background: linear-gradient(135deg, #dc2626, #ef4444); }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def header(title, subtitle):
    st.markdown(
        f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


def quiz_as_text(quiz):
    lines = [f"Quiz: {quiz['topic']} ({quiz['level']})", ""]
    for i, q in enumerate(quiz["questions"], 1):
        lines.append(f"{i}. {q['question']}")
        for letter, option in zip("ABCD", q["options"]):
            lines.append(f"   {letter}. {option}")
        lines.append("")
    lines.append("Answer key:")
    for i, q in enumerate(quiz["questions"], 1):
        lines.append(f"{i}. {'ABCD'[q['answer_index']]}")
    return "\n".join(lines)


# ---------- Page: Dashboard ----------
def page_dashboard():
    header("📊 Dashboard", "Your quizzes and results at a glance")
    quizzes = data["quizzes"]

    rows = []
    for q in quizzes:
        for a in q["scores"]:
            rows.append(
                {
                    "Date": a["date"],
                    "Quiz": q["topic"],
                    "Score": f"{a['correct']} / {a['total']}",
                    "Percent": a["percent"],
                    "Passing mark": f"{q.get('pass_mark', 60)}%",
                    "Result": "✅ Pass" if attempt_passed(q, a) else "❌ Fail",
                }
            )
    rows.sort(key=lambda r: r["Date"], reverse=True)

    attempts = len(rows)
    average = round(sum(r["Percent"] for r in rows) / attempts, 1) if attempts else 0
    passes = sum(1 for r in rows if r["Result"].startswith("✅"))
    pass_rate = round(passes / attempts * 100, 1) if attempts else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Quizzes", len(quizzes))
    c2.metric("Attempts", attempts)
    c3.metric("Average score", f"{average}%")
    c4.metric("Pass rate", f"{pass_rate}%")
    st.caption(
        "Average score = sum of all attempt percentages ÷ number of attempts. "
        "Pass rate = passed attempts ÷ all attempts × 100."
    )

    if not rows:
        st.info("No attempts yet. Create a quiz and take it to see results here.")
        return

    st.subheader("Average score per quiz (%)")
    chart = {}
    for i, q in enumerate(quizzes, 1):
        if q["scores"]:
            avg = sum(a["percent"] for a in q["scores"]) / len(q["scores"])
            chart[f"{i}. {q['topic']}"] = round(avg, 1)
    st.bar_chart(chart)

    st.subheader("Recent attempts")
    st.dataframe(rows[:10], hide_index=True)


# ---------- Page: Create Quiz ----------
def page_create():
    header("✨ Create Quiz", "Describe the topic and the AI writes the questions")

    topic = st.text_input("Topic", placeholder="e.g. Fire safety at work")
    col1, col2 = st.columns(2)
    level = col1.selectbox(
        "Audience level", ["Beginner", "Intermediate", "Advanced", "Professional"]
    )
    count = col2.slider("Number of questions", 3, 15, 5)

    pass_mark = st.slider("Passing mark (%)", 1, 100, int(data["pass_mark"]))
    need = required_correct(count, pass_mark)
    st.caption(
        f"With {count} questions and a {pass_mark}% passing mark, "
        f"a taker needs at least {need} correct answers to pass."
    )

    if st.button("Generate Quiz"):
        if not topic.strip():
            st.warning("Please enter a topic.")
            return
        try:
            with st.spinner("Generating your quiz..."):
                questions = generate_quiz(topic.strip(), level, count)
            data["quizzes"].append(
                {
                    "id": datetime.now().strftime("%Y%m%d%H%M%S"),
                    "topic": topic.strip(),
                    "level": level,
                    "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "pass_mark": pass_mark,
                    "questions": questions,
                    "scores": [],
                }
            )
            data["pass_mark"] = pass_mark  # remember as the next default
            save_data()
            st.success(
                f"Quiz saved with {len(questions)} questions. "
                "Open 'My Quizzes' in the menu to take it."
            )
        except KeyError:
            st.error("GROQ_API_KEY is missing. Add it in the app's Secrets.")
        except Exception as e:
            st.error(f"Could not generate the quiz: {e}")


# ---------- Page: My Quizzes ----------
def page_quizzes():
    header("📚 My Quizzes", "Take, review, download or delete your quizzes")
    quizzes = data["quizzes"]
    if not quizzes:
        st.info("No quizzes yet. Create your first one.")
        return

    labels = [f"{q['topic']} ({q['level']}) - {q['created']}" for q in quizzes]
    index = st.selectbox(
        "Choose a quiz", range(len(labels)), format_func=lambda i: labels[i]
    )
    quiz = quizzes[index]
    total = len(quiz["questions"])
    pass_mark = quiz.get("pass_mark", data["pass_mark"])
    need = required_correct(total, pass_mark)

    c1, c2, c3 = st.columns(3)
    c1.metric("Questions", total)
    c2.metric("Passing mark", f"{pass_mark}%")
    c3.metric("Correct needed", f"{need} / {total}")

    with st.expander("Change passing mark"):
        new_mark = st.number_input(
            "Passing mark (%)", 1, 100, int(pass_mark), key=f"pm_{quiz['id']}"
        )
        if st.button("Save passing mark", key=f"save_pm_{quiz['id']}"):
            quiz["pass_mark"] = int(new_mark)
            save_data()
            st.rerun()

    st.divider()
    with st.form(f"form_{quiz['id']}"):
        answers = []
        for i, q in enumerate(quiz["questions"]):
            answers.append(
                st.radio(f"{i + 1}. {q['question']}", q["options"], index=None)
            )
        submitted = st.form_submit_button("Submit Answers")

    if submitted:
        correct = 0
        for q, picked in zip(quiz["questions"], answers):
            if picked is not None and q["options"].index(picked) == q["answer_index"]:
                correct += 1
        pct = percent(correct, total)
        passed = correct >= need

        quiz["scores"].append(
            {
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "correct": correct,
                "total": total,
                "percent": pct,
                "pass_mark": pass_mark,
                "passed": passed,
            }
        )
        save_data()

        css, word = ("pass", "PASSED 🎉") if passed else ("fail", "NOT PASSED")
        st.markdown(
            f'<div class="result {css}"><h2>{word}</h2>'
            f"<p>Score: {correct} / {total} = {pct}%</p></div>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"How it is calculated: {correct} correct ÷ {total} questions × 100 = {pct}%. "
            f"Passing mark {pass_mark}% means at least {need} correct answers are needed. "
            f"You got {correct}, so the result is {'PASS' if passed else 'FAIL'}. "
            "Unanswered questions count as wrong."
        )
        for i, (q, picked) in enumerate(zip(quiz["questions"], answers), 1):
            right = q["options"][q["answer_index"]]
            if picked == right:
                st.success(f"{i}. Correct: {right}")
            else:
                st.error(f"{i}. Your answer: {picked or 'none'} | Correct: {right}")
            st.caption(q.get("explanation", ""))

    if quiz["scores"]:
        st.subheader("Attempt history")
        history = [
            {
                "Date": a["date"],
                "Score": f"{a['correct']} / {a['total']}",
                "Percent": a["percent"],
                "Result": "✅ Pass" if attempt_passed(quiz, a) else "❌ Fail",
            }
            for a in reversed(quiz["scores"])
        ]
        st.dataframe(history, hide_index=True)

    st.divider()
    st.download_button(
        "Download Quiz (.txt)", quiz_as_text(quiz), file_name=f"quiz_{quiz['id']}.txt"
    )
    confirm = st.checkbox("I want to delete this quiz", key=f"del_{quiz['id']}")
    if st.button("Delete Quiz") and confirm:
        quizzes.pop(index)
        save_data()
        st.rerun()


# ---------- App ----------
st.set_page_config(page_title="AI Quiz Generator", page_icon="📝", layout="wide")

if "data" not in st.session_state:
    st.session_state.data = load_data()
data = st.session_state.data

with st.sidebar:
    st.markdown("## 📝 Quiz Generator")
    page = st.radio(
        "Menu",
        ["📊 Dashboard", "✨ Create Quiz", "📚 My Quizzes"],
        label_visibility="collapsed",
    )
    st.divider()
    choice = st.radio(
        "Theme", ["Light", "Dark"], index=0 if data["theme"] == "Light" else 1
    )
    if choice != data["theme"]:
        data["theme"] = choice
        save_data()
        st.rerun()

apply_style(data["theme"])

if page == "📊 Dashboard":
    page_dashboard()
elif page == "✨ Create Quiz":
    page_create()
else:
    page_quizzes()
