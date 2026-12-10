"""AI Quiz Generator - Streamlit UI + free Groq model.

Data (quizzes, scores, theme) is saved in data.json so it survives restarts.
Scores are calculated in plain Python (never by the AI):
    percentage = correct answers / total questions * 100
"""

import json
import os
from datetime import datetime

import streamlit as st
from groq import Groq

DATA_FILE = "data.json"
MODEL = "llama-3.3-70b-versatile"  # free Groq model


# ---------- Saving and loading ----------
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {"theme": "Light", "quizzes": []}


def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(st.session_state.data, f, indent=2, ensure_ascii=False)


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
        bg, text, box, border = "#0e1117", "#fafafa", "#1c2230", "#3a4256"
    else:
        bg, text, box, border = "#ffffff", "#1a1a1a", "#f2f4f8", "#c9cfdb"
    st.markdown(
        f"""
        <style>
        .stApp, [data-testid="stSidebar"], [data-testid="stHeader"] {{
            background-color: {bg}; color: {text};
        }}
        .stApp p, .stApp label, .stApp span, .stApp h1, .stApp h2,
        .stApp h3, .stApp li, .stApp div[data-testid="stMarkdownContainer"] {{
            color: {text};
        }}
        input, textarea, div[data-baseweb="select"] > div {{
            background-color: {box} !important; color: {text} !important;
            border-color: {border} !important;
        }}
        .stButton > button, .stFormSubmitButton > button,
        .stDownloadButton > button {{
            width: 100%; height: 3.4rem; font-size: 1.2rem; font-weight: 600;
            border-radius: 12px; border: 2px solid {border};
            background-color: {box}; color: {text};
        }}
        .stButton > button:hover, .stFormSubmitButton > button:hover,
        .stDownloadButton > button:hover {{
            border-color: #ff4b4b; color: #ff4b4b;
        }}
        </style>
        """,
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


# ---------- App ----------
st.set_page_config(page_title="AI Quiz Generator", page_icon="📝", layout="centered")

if "data" not in st.session_state:
    st.session_state.data = load_data()
data = st.session_state.data

with st.sidebar:
    st.header("Settings")
    choice = st.radio(
        "Theme", ["Light", "Dark"], index=0 if data["theme"] == "Light" else 1
    )
    if choice != data["theme"]:
        data["theme"] = choice
        save_data()
        st.rerun()

apply_style(data["theme"])
st.title("📝 AI Quiz Generator")

create_tab, quizzes_tab = st.tabs(["✨ Create Quiz", "📚 My Quizzes"])

# --- Create tab ---
with create_tab:
    topic = st.text_input("Topic", placeholder="e.g. Fire safety at work")
    level = st.selectbox(
        "Audience level", ["Beginner", "Intermediate", "Advanced", "Professional"]
    )
    count = st.slider("Number of questions", 3, 15, 5)

    if st.button("Generate Quiz"):
        if not topic.strip():
            st.warning("Please enter a topic.")
        else:
            try:
                with st.spinner("Generating..."):
                    questions = generate_quiz(topic.strip(), level, count)
                data["quizzes"].append(
                    {
                        "id": datetime.now().strftime("%Y%m%d%H%M%S"),
                        "topic": topic.strip(),
                        "level": level,
                        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "questions": questions,
                        "scores": [],
                    }
                )
                save_data()
                st.success(
                    f"Quiz saved with {len(questions)} questions. "
                    "Open the 'My Quizzes' tab."
                )
            except KeyError:
                st.error("GROQ_API_KEY is missing. Add it in the app's Secrets.")
            except Exception as e:
                st.error(f"Could not generate the quiz: {e}")

# --- My Quizzes tab ---
with quizzes_tab:
    if not data["quizzes"]:
        st.info("No quizzes yet. Create your first one.")
    else:
        labels = [
            f"{q['topic']} ({q['level']}) - {q['created']}" for q in data["quizzes"]
        ]
        index = st.selectbox(
            "Choose a quiz", range(len(labels)), format_func=lambda i: labels[i]
        )
        quiz = data["quizzes"][index]
        total = len(quiz["questions"])

        if quiz["scores"]:
            best = max(s["percent"] for s in quiz["scores"])
            st.caption(f"Attempts: {len(quiz['scores'])}  |  Best score: {best}%")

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
            percent = round(correct / total * 100, 1)

            quiz["scores"].append(
                {
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "correct": correct,
                    "total": total,
                    "percent": percent,
                }
            )
            save_data()

            st.subheader(f"Score: {correct} / {total} = {percent}%")
            st.caption(
                f"How it is calculated: {correct} correct ÷ {total} questions × 100 "
                f"= {percent}%. Unanswered questions count as wrong."
            )
            for i, (q, picked) in enumerate(zip(quiz["questions"], answers), 1):
                right = q["options"][q["answer_index"]]
                if picked == right:
                    st.success(f"{i}. Correct: {right}")
                else:
                    st.error(f"{i}. Your answer: {picked or 'none'} | Correct: {right}")
                st.caption(q.get("explanation", ""))

        st.download_button(
            "Download Quiz (.txt)",
            quiz_as_text(quiz),
            file_name=f"quiz_{quiz['id']}.txt",
        )
        if st.button("Delete This Quiz"):
            data["quizzes"].pop(index)
            save_data()
            st.rerun()
