# Import Flask tools for building a web application
from flask import Flask, render_template, request, redirect, url_for, session

# Import built-in Python modules
import time        # Used to measure the 10-minute time limit
import csv         # Used to read questions from a CSV file
import random      # Used to randomize question order and jumble spelling words
import os          # Used to check if a file exists
import json        # Used to read/write JSON files for streak tracking
from datetime import date, timedelta
from pathlib import Path
# Create the Flask app
app = Flask(__name__)

# Secret key is required to store session data (user progress)
app.secret_key = "ia-secret-key"

# ---------------- CONFIGURATION ----------------

# Maximum allowed time for the quiz (10 minutes)
MAX_TIME = 10 * 60  # 10 minutes in seconds 
QUESTION_TIME_LIMITS = {
    "easy": 20,
    "medium": 40,
    "hard": 60
}
REDEEM_CSV = Path("redemption_questions.csv")


# File that stores the quiz questions
FLASHCARDS_FILE = "flashcards.csv"

# File that stores accumulated quiz scores
PROGRESS_FILE = "progress.txt"
STREAK_FILE = "streaks.json"


POSITIVE_FEEDBACK = [
    "⭐ Great job!",
    "🔥 Correct!",
    "🎉 Nice work!",
    "👏 Well done!",
    "💪 Keep it up!"
]

ENCOURAGING_FEEDBACK = [
    "😊 Nice try!",
    "💡 Almost there!",
    "🌱 Keep going!",
    "👍 You’re learning!",
    "✨ Don’t give up!"
]

# ---------------- HELPER FUNCTIONS ----------------


def load_redemption_question():
    if not REDEEM_CSV.exists():
        return None

    with open(REDEEM_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        questions = [q for q in reader if q.get("difficulty") == "hard"]

    if not questions:
        return None

    return random.choice(questions)


def get_streak_status(username):
    username = normalize_username(username)
    streaks = load_streaks()

    user = streaks.get(username)
    if not user or not user.get("last_play_date"):
        return "new"   # first-time user

    last_date = date.fromisoformat(user["last_play_date"])
    today = date.today()

    if last_date == today or last_date == today - timedelta(days=1):
        return "ok"

    return "missed"
def load_streaks():
    if not os.path.exists(STREAK_FILE):
        return {}

    with open(STREAK_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            # File exists but is empty or corrupted
            return {}


def normalize_username(username):
    return username.strip().lower()


def get_current_streak(username):
    username = normalize_username(username)
    streaks = load_streaks()

    user = streaks.get(username)
    if not user:
        return 0

    return user.get("current_streak", 0)



def save_streaks(data):
    with open(STREAK_FILE, "w") as f:
        json.dump(data, f)

def update_daily_streak(username):
    username = normalize_username(username)
    today = date.today()
    streaks = load_streaks()

    user_data = streaks.get(username, {
        "current_streak": 0,
        "last_play_date": None
    })

    last_date = (
        date.fromisoformat(user_data["last_play_date"])
        if user_data["last_play_date"]
        else None
    )

    if last_date == today:
        # Already counted today → do nothing
        pass

    elif last_date == today - timedelta(days=1):
        # Consecutive day → increment streak
        user_data["current_streak"] += 1

    else:
        # Missed a day or first time → reset streak
        user_data["current_streak"] = 1

    user_data["last_play_date"] = today.isoformat()
    streaks[username] = user_data
    save_streaks(streaks)

    return user_data["current_streak"]


def reset_quiz_session():
    quiz_keys = [
        "questions",
        "index",
        "score",
        "start_time",
        "quiz_type",
        "answers_log",      
        "feedback",
        "feedback_type",
        "correct_answer",
    ]

    for key in quiz_keys:
        session.pop(key, None)


def get_total_score():
    if os.path.exists(PROGRESS_FILE):
        try:
            with open(PROGRESS_FILE) as f:
                return int(f.read())
        except:
            return 0
    return 0



# Shuffle letters of a word (used for spelling questions)
def jumble_word(word):
    letters = list(word)

    # Keep shuffling until the word is different from the original
    while True:
        random.shuffle(letters)
        jumbled = "".join(letters)
        if jumbled.upper() != word.upper():
            return jumbled
        
# ---------------- SC3: INPUT VALIDATION ----------------
def validate_input(user_input, qtype):
    # Math input must be a number
    if qtype == "math":
        try:
            value = float(user_input)
            return True, str(value), None
        except ValueError:
            return False, None, "❗ Please enter a valid number."

    # Spelling input must be letters only
    if qtype == "spelling":
        if not user_input.isalpha():
            return False, None, "❗ Letters only for spelling."
        return True, user_input.strip(), None

    return False, None, "❗ Invalid input."




# ---------------- SC4 + SC6: LOAD QUESTIONS SAFELY ----------------
# Loads all quiz questions once at startup.
# Includes file validation and error handling to prevent crashes
# if the CSV file is missing or corrupted.
def load_flashcards():
    flashcards = {
        "easy": [],
        "medium": [],
        "hard": []
    }

    try:
        with open(FLASHCARDS_FILE, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)

            # Validate required columns
            required_fields = {"question", "answer", "difficulty", "type"}
            if not required_fields.issubset(reader.fieldnames):
                print("Error: CSV file is missing required columns.")
                return None

            for row in reader:
                difficulty = row.get("difficulty")

                # Validate difficulty values
                if difficulty not in flashcards:
                    print(f"Warning: Invalid difficulty '{difficulty}' skipped.")
                    continue

                flashcards[difficulty].append(row)

        return flashcards

    except FileNotFoundError:
        print(f"Error: The file '{FLASHCARDS_FILE}' was not found.")
        return None

    except csv.Error:
        print("Error: The CSV file is corrupted or improperly formatted.")
        return None

    except Exception as e:
        print(f"Unexpected error while loading flashcards: {e}")
        return None



# Load all flashcards once when the app starts
ALL_FLASHCARDS = load_flashcards()

if ALL_FLASHCARDS is None:
    raise RuntimeError("Application failed to start due to flashcard loading error.")

@app.route("/whatsyourname", methods=["GET", "POST"])
def whatsyourname():
    if request.method == "POST":
        name = request.form.get("name", "").strip()

        if not name:
            return render_template(
                "whatsyourname.html",
                error="Please enter your name 🙂"
            )

        # Save name in session
        session["user_name"] = name
        print(f"User name set to: {name}")
        return redirect(url_for("main"))


    return render_template("whatsyourname.html")


# ---------------- LANDING PAGE ----------------
@app.route("/")
def landing():
    return render_template("landing.html")



# ---------------- MAIN PAGE ----------------
@app.route("/main")
def main():
    reset_quiz_session()
    session["answers_log"] = []

    total_score = get_total_score()

    if "user_name" not in session:
        return redirect(url_for("whatsyourname"))

    username = session["user_name"]
    normalized = normalize_username(username)

    current_streak = get_current_streak(normalized)
    streak_status = get_streak_status(normalized)

    return render_template(
        "index.html",
        user_name=username,
        total_score=total_score,
        current_streak=current_streak,
        streak_status=streak_status
    )


# ---------------- STREAK REDEMPTION ----------------
@app.route("/redeem-streak", methods=["GET", "POST"])
def redeem_streak():
    if "user_name" not in session:
        return redirect(url_for("whatsyourname"))

    username = normalize_username(session["user_name"])

    # Only allow redemption if streak was missed
    if get_streak_status(username) != "missed":
        return redirect(url_for("main"))

    question = load_redemption_question()

    print(f"Redemption question loaded: {question}")    
    # Safety fallback
    if not question:
        return redirect(url_for("main"))

    correct_answer = question["answer"].strip()

    if request.method == "POST":
        user_answer = request.form["answer"].strip()

        streaks = load_streaks()
        user = streaks.get(username)

        if user_answer == correct_answer:
            # ✅ Restore streak
            user["current_streak"] += 1
            user["last_play_date"] = date.today().isoformat()
        else:
            # ❌ Fail redemption
            user["current_streak"] = 0
            user["last_play_date"] = None

        streaks[username] = user
        save_streaks(streaks)

        return redirect(url_for("main"))

    return render_template(
        "redeem.html",
        question=question["question"]
    )



# ---------------- QUIZ TYPE + DIFFICULTY SELECTION ----------------
@app.route("/choose/<quiz_type>", methods=["GET", "POST"])
def choose(quiz_type):
    if request.method == "POST":
        difficulty = request.form["difficulty"]

        # Filter questions by difficulty AND quiz type (math or spelling)
        questions = [
            q for q in ALL_FLASHCARDS[difficulty]
            if q.get("type") == quiz_type
        ]

        # Randomize question order
        random.shuffle(questions)

        # Store quiz data in session
        session["quiz_type"] = quiz_type
        session["questions"] = questions
        session["index"] = 0
        session["score"] = 0
        session["start_time"] = time.time()

        return redirect(url_for("quiz"))

    # Page title based on quiz type
    title = "Math Challenge" if quiz_type == "math" else "Spelling Bee"
    return render_template("choose.html", title=title)


@app.route("/quiz/next")
def quiz_next():
    session["index"] += 1
    session.pop("question_start_time", None)
    session.pop("question_time_limit", None)
    return redirect(url_for("quiz"))


@app.route("/quiz/answer", methods=["POST"])
def quiz_answer():
    index = session["index"]
    questions = session["questions"]
    current = questions[index]

    user_answer = request.form["answer"].strip()
    qtype = current.get("type", "math")

    is_valid, cleaned_input, error = validate_input(user_answer, qtype)

    # ---------------- VALIDATION ERROR ----------------
    if not is_valid:
        remaining = int(
            session["question_time_limit"]
            - (time.time() - session["question_start_time"])
        )

        return render_template(
            "quiz.html",
            question=current["question"],
            remaining=max(0, remaining),
            qtype=qtype,
            jumbled=jumble_word(current["answer"]) if qtype == "spelling" else None,
            definition=current.get("definition"),
            error=error,
            feedback=None,
            feedback_type=None,
            correct_answer=None,
            current_q=index + 1,
            total_q=len(questions),
            freeze=False
        )

    # ---------------- VALID ANSWER ----------------
    correct_answer = current["answer"]

    if qtype == "math":
        is_correct = float(cleaned_input) == float(correct_answer)
    else:
        is_correct = cleaned_input.upper() == correct_answer.upper()

    session.setdefault("answers_log", []).append({
        "question": current["question"],
        "user_answer": user_answer,
        "correct_answer": correct_answer,
        "is_correct": is_correct,
        "type": qtype
    })

    if is_correct:
        session["score"] += 1
        feedback = random.choice(POSITIVE_FEEDBACK)
        feedback_type = "success"
        correct_answer = None
    else:
        feedback = random.choice(ENCOURAGING_FEEDBACK)
        feedback_type = "error"

    # ✅ RETURN FEEDBACK SCREEN (THIS WAS MISSING)
    return render_template(
        "quiz.html",
        question=current["question"],
        remaining=0,
        qtype=qtype,
        jumbled=jumble_word(current["answer"]) if qtype == "spelling" else None,
        definition=current.get("definition"),
        error=None,
        feedback=feedback,
        feedback_type=feedback_type,
        correct_answer=correct_answer,
        current_q=index + 1,
        total_q=len(questions),
        freeze=True
    )


# ---------------- SC1: TIMED QUIZ ----------------
@app.route("/quiz")
def quiz():
    index = session["index"]
    questions = session["questions"]

    # End quiz
    if index >= len(questions):
        return redirect(url_for("result"))

    current = questions[index]
    qtype = current.get("type", "math")
    difficulty = current.get("difficulty", "average")

    # Prepare spelling
    jumbled = definition = None
    if qtype == "spelling":
        jumbled = jumble_word(current["answer"])
        definition = current.get("definition", "")

    # Timer init
    if "question_start_time" not in session:
        session["question_start_time"] = time.time()
        session["question_time_limit"] = QUESTION_TIME_LIMITS[difficulty]

    elapsed = time.time() - session["question_start_time"]
    remaining = int(session["question_time_limit"] - elapsed)

    # ⏰ TIMEOUT
    if remaining <= 0:
        session.setdefault("answers_log", []).append({
            "question": current["question"],
            "user_answer": "⏰ Time Up",
            "correct_answer": current["answer"],
            "is_correct": False,
            "type": qtype
        })

        session["feedback"] = "⏰ Time’s up!"
        session["feedback_type"] = "error"

        return redirect(url_for("quiz_next"))

    # Pop feedback (if any)
    feedback = session.pop("feedback", None)
    feedback_type = session.pop("feedback_type", None)
    correct_answer = session.pop("correct_answer", None)

    return render_template(
        "quiz.html",
        question=current["question"],
        remaining=remaining,
        qtype=qtype,
        jumbled=jumbled,
        definition=definition,
        feedback=feedback,
        feedback_type=feedback_type,
        correct_answer=correct_answer,
        current_q=index + 1,
        total_q=len(questions),
        freeze=False
    )

# @app.route("/quiz", methods=["GET", "POST"])
# def quiz():
#     index = session["index"]
#     questions = session["questions"]

#     # ✅ End quiz if all questions answered
#     if index >= len(questions):
#         return redirect(url_for("result"))

#     current = questions[index]
#     current_q = index + 1
#     total_q = len(questions)

#     qtype = current.get("type", "math")
#     difficulty = current.get("difficulty", "average")

#     jumbled = None
#     definition = None
#     error = None

#     # Prepare spelling display
#     if qtype == "spelling":
#         jumbled = jumble_word(current["answer"])
#         definition = current.get("definition", "")

#     # ---------------- START PER-QUESTION TIMER ----------------
#     if "question_start_time" not in session:
#         session["question_start_time"] = time.time()
#         session["question_time_limit"] = QUESTION_TIME_LIMITS[difficulty]

#     elapsed = time.time() - session["question_start_time"]
#     remaining = int(session["question_time_limit"] - elapsed)

#     # ---------------- TIMEOUT HANDLING ----------------
#     if remaining <= 0:
#         correct_answer = current["answer"]

#         if "answers_log" not in session:
#             session["answers_log"] = []

#         session["answers_log"].append({
#             "question": current["question"],
#             "user_answer": "⏰ Time Up",
#             "correct_answer": correct_answer,
#             "is_correct": False,
#             "type": qtype
#         })

#         session["feedback"] = "⏰ Time’s up!"
#         session["feedback_type"] = "error"

#         session["index"] += 1
#         session.pop("question_start_time", None)
#         session.pop("question_time_limit", None)

#         return redirect(url_for("quiz"))

#     # ---------------- FORM SUBMIT ----------------
#     if request.method == "POST":
#         user_answer = request.form["answer"].strip()
#         correct_answer = current["answer"]

#         # ✅ INPUT VALIDATION
#         is_valid, cleaned_input, error = validate_input(user_answer, qtype)

#         if not is_valid:
#             return render_template(
#                 "quiz.html",
#                 question=current["question"],
#                 remaining=remaining,
#                 qtype=qtype,
#                 jumbled=jumbled,
#                 definition=definition,
#                 error=error,
#                 current_q=current_q,
#                 total_q=total_q
#             )

#         # ✅ CHECK ANSWER
#         if qtype == "math":
#             is_correct = float(cleaned_input) == float(correct_answer)
#         else:
#             is_correct = cleaned_input.strip().upper() == correct_answer.strip().upper()

#         # Ensure answers_log exists
#         if "answers_log" not in session:
#             session["answers_log"] = []

#         session["answers_log"].append({
#             "question": current["question"],
#             "user_answer": user_answer,
#             "correct_answer": correct_answer,
#             "is_correct": is_correct,
#             "type": qtype
#         })
#         session.modified = True

#         # Feedback
#         if is_correct:
#             session["score"] += 1
#             session["feedback"] = random.choice(POSITIVE_FEEDBACK)
#             session["feedback_type"] = "success"
#         else:
#             session["feedback"] = random.choice(ENCOURAGING_FEEDBACK)
#             session["feedback_type"] = "error"
#             session["correct_answer"] = correct_answer

#         # Move to next question
#         session["index"] += 1
#         session.pop("question_start_time", None)
#         session.pop("question_time_limit", None)

#         return redirect(url_for("quiz"))

#     # ---------------- DISPLAY QUIZ ----------------
#     feedback = session.pop("feedback", None)
#     feedback_type = session.pop("feedback_type", None)
#     correct_answer = session.pop("correct_answer", None)

#     return render_template(
#         "quiz.html",
#         question=current["question"],
#         remaining=remaining,
#         qtype=qtype,
#         jumbled=jumbled,
#         definition=definition,
#         error=None,
#         feedback=feedback,
#         feedback_type=feedback_type,
#         correct_answer=correct_answer,
#         current_q=current_q,
#         total_q=total_q
#     )







# ---------------- SC2: SCORE SAVING ----------------
@app.route("/result")
def result():
    score = session.get("score", 0)
    save_score(score)
    total_score = get_total_score()
    username = session.get("user_name", "Player")

    answers_log = session.get("answers_log", [])
        # 🔥 UPDATE DAILY STREAK
    current_streak = update_daily_streak(username)

    return render_template(
        "result.html",
        score=score,
        total_score=total_score,
        username=username,
        current_streak=current_streak,
        answers_log=answers_log
    )



# Save accumulated score to file
def save_score(current_score):
    previous = 0

    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f:
            try:
                previous = int(f.read())
            except:
                previous = 0

    total = previous + current_score

    with open(PROGRESS_FILE, "w") as f:
        f.write(str(total))


# ---------------- TIME UP PAGE ----------------
@app.route("/done")
def done():
    score = session.get("score", 0)

    # Save the score even if time runs out
    save_score(score)

    total_score = get_total_score()

    return render_template(
        "done.html",
        current_score=score,
        total_score=total_score
    )



# ---------------- APP ENTRY POINT ----------------
if __name__ == "__main__":
    app.run(debug=True)
