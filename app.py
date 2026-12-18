
import os
import json
import time

from flask import Flask, render_template, request, redirect, url_for, flash, session
from database import get_db_connection
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
from google import genai

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "interviewmate_secret_123")


# GEMINI AI EVALUATION
def evaluate_interview_answers(answers, category, difficulty):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("Gemini API key .env file mein nahi mili.")

    client = genai.Client(api_key=api_key)

    prompt = f"""
You are an expert technical and HR interview evaluator.

Interview category: {category}
Difficulty: {difficulty}

Evaluate each of the following interview answers fairly.

Questions and answers:
{json.dumps(answers, ensure_ascii=False)}

Return ONLY valid JSON. Do not use markdown or code fences.

Use exactly this JSON structure:
{{
  "evaluations": [
    {{
      "score": 7,
      "feedback": "Short explanation of the answer quality.",
      "strengths": "What the candidate did well.",
      "missing_points": "Important points missing from the answer.",
      "improved_answer": "A better sample answer."
    }}
  ],
  "overall_feedback": "Short overall interview feedback."
}}

Rules:
- Give a score between 0 and 10.
- Evaluate according to the selected category and difficulty.
- Be fair to beginner candidates.
- Do not give high marks to empty or irrelevant answers.
- Keep each feedback field concise and useful.
- Return exactly one evaluation for each submitted answer.
"""

    response = client.interactions.create(
        model="gemini-3.5-flash-lite",
        input=prompt,
        store=False
    )

    result_text = response.output_text

    if not result_text:
        raise ValueError("Gemini ne koi evaluation response nahi diya.")

    result_text = result_text.strip()

    if result_text.startswith("```"):
        result_text = result_text.replace("```json", "", 1)
        result_text = result_text.replace("```", "")
        result_text = result_text.strip()

    result = json.loads(result_text)

    evaluations = result.get("evaluations", [])

    if len(evaluations) != len(answers):
        raise ValueError("AI evaluation mein answers ki count match nahi hui.")

    return result


# INTERVIEW QUESTIONS
INTERVIEW_QUESTIONS = {
    "Python": {
        "Beginner": [
            "What is Python?",
            "What are variables in Python?",
            "What is the difference between a list and a tuple?"
        ],
        "Intermediate": [
            "What are decorators in Python?",
            "Explain Python inheritance.",
            "What is the difference between deep copy and shallow copy?"
        ],
        "Advanced": [
            "Explain Python memory management.",
            "What are generators and how do they work?",
            "Explain multithreading and multiprocessing in Python."
        ]
    },

    "Java": {
        "Beginner": [
            "What is Java?",
            "What is a class and object?",
            "What is inheritance in Java?"
        ],
        "Intermediate": [
            "Explain method overloading and overriding.",
            "What is an interface in Java?",
            "Explain exception handling."
        ],
        "Advanced": [
            "Explain JVM architecture.",
            "What is multithreading in Java?",
            "Explain garbage collection."
        ]
    },

    "Data Analyst": {
        "Beginner": [
            "What is Data Analysis?",
            "What is the difference between data and information?",
            "What is SQL?"
        ],
        "Intermediate": [
            "What is the difference between WHERE and HAVING?",
            "Explain INNER JOIN and LEFT JOIN.",
            "What is data cleaning?"
        ],
        "Advanced": [
            "Explain window functions in SQL.",
            "How would you handle missing data?",
            "Explain the difference between correlation and causation."
        ]
    },

    "Web Development": {
        "Beginner": [
            "What is HTML?",
            "What is CSS?",
            "What is JavaScript?"
        ],
        "Intermediate": [
            "Explain responsive web design.",
            "What is the DOM?",
            "What is the difference between GET and POST?"
        ],
        "Advanced": [
            "Explain REST API architecture.",
            "What is authentication and authorization?",
            "How does web security work?"
        ]
    },

    "HR Interview": {
        "Beginner": [
            "Tell me about yourself.",
            "What are your strengths?",
            "Why should we hire you?"
        ],
        "Intermediate": [
            "Where do you see yourself in five years?",
            "How do you handle pressure?",
            "Describe a challenge you have overcome."
        ],
        "Advanced": [
            "Tell us about a professional failure and what you learned.",
            "How would you handle a disagreement with your manager?",
            "Why do you want to work with our company?"
        ]
    }
}


# SAVE INTERVIEW IN MYSQL
def save_interview_history(answers, evaluations, category, difficulty, overall_feedback):

    scores = []

    for evaluation in evaluations:
        try:
            score = float(evaluation.get("score", 0))
            score = max(0, min(10, score))
        except (ValueError, TypeError):
            score = 0

        scores.append(score)

    total_score = round(sum(scores), 2)
    average_score = round(total_score / len(scores), 2) if scores else 0

    db = get_db_connection()

    if db is None:
        raise Exception("Database connection failed while saving interview history.")

    cursor = db.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO interview_history
            (user_id, category, difficulty, total_questions,
             total_score, average_score, overall_feedback,
             answers_json, evaluations_json)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                session["user_id"],
                category,
                difficulty,
                len(answers),
                total_score,
                average_score,
                overall_feedback,
                json.dumps(answers, ensure_ascii=False),
                json.dumps(evaluations, ensure_ascii=False)
            )
        )

        db.commit()
        return cursor.lastrowid

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# HOME PAGE
@app.route('/')
def home():
    return render_template('index.html')


# REGISTER
@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not name or not email or not password:
            flash("Please fill all the fields.")
            return redirect(url_for('register'))

        if len(password) < 8:
            flash("Password must be at least 8 characters long.")
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)
        db = get_db_connection()

        if db is None:
            flash("Database connection failed!")
            return redirect(url_for('register'))

        cursor = db.cursor()

        try:
            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                (name, email, hashed_password)
            )
            db.commit()
            flash("Registration successful! Please login.")
            return redirect(url_for('login'))

        except Exception:
            db.rollback()
            flash("This email may already be registered.")

        finally:
            cursor.close()
            db.close()

    return render_template('register.html')


# LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not email or not password:
            flash("Please enter email and password.")
            return redirect(url_for('login'))

        db = get_db_connection()

        if db is None:
            flash("Database connection failed!")
            return redirect(url_for('login'))

        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()

            if user and check_password_hash(user['password'], password):
                session.clear()
                session['user_id'] = user['id']
                session['user_name'] = user['name']
                session['user_email'] = user['email']

                flash("Login successful!")
                return redirect(url_for('dashboard'))

            flash("Invalid email or password.")

        finally:
            cursor.close()
            db.close()

    return render_template('login.html')


# DASHBOARD

# DASHBOARD
@app.route('/dashboard')
def dashboard():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    # Current session performance (existing feature)
    answers = session.get('interview_answers', [])
    evaluations = session.get('ai_evaluations', [])

    average_score = 0
    strongest_answer = None
    weakest_answer = None

    if evaluations:
        scores = []

        for evaluation in evaluations:
            try:
                score = float(evaluation.get('score', 0))
                score = max(0, min(10, score))
            except (ValueError, TypeError):
                score = 0

            scores.append(score)

        if scores:
            average_score = round(sum(scores) / len(scores), 1)
            strongest_answer = evaluations[scores.index(max(scores))]
            weakest_answer = evaluations[scores.index(min(scores))]

    # Permanent statistics from MySQL
    db = get_db_connection()

    if db is None:
        flash("Database connection failed!")
        return redirect(url_for('login'))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_interviews,
                COALESCE(ROUND(AVG(average_score), 1), 0) AS overall_average,
                COALESCE(MAX(average_score), 0) AS highest_score,
                COALESCE(SUM(total_questions), 0) AS db_total_questions
            FROM interview_history
            WHERE user_id = %s
            """,
            (session['user_id'],)
        )

        stats = cursor.fetchone()

        cursor.execute(
            """
            SELECT id, category, difficulty, total_questions,
                   total_score, average_score, created_at
            FROM interview_history
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT 5
            """,
            (session['user_id'],)
        )

        recent_history = cursor.fetchall()

    except Exception as e:
        print("Dashboard Statistics Error:", str(e))
        flash("Could not load performance statistics.")

        stats = {
            'total_interviews': 0,
            'overall_average': 0,
            'highest_score': 0,
            'db_total_questions': 0
        }
        recent_history = []

    finally:
        cursor.close()
        db.close()

    return render_template(
        'dashboard.html',
        username=session['user_name'],

        # Existing session performance
        answers=answers,
        evaluations=evaluations,
        total_questions=len(answers),
        average_score=average_score,
        strongest_answer=strongest_answer,
        weakest_answer=weakest_answer,

        # Permanent database performance
        total_interviews=stats['total_interviews'],
        overall_average=stats['overall_average'],
        highest_score=stats['highest_score'],
        db_total_questions=stats['db_total_questions'],
        recent_history=recent_history
    )



# INTERVIEW SETUP
@app.route('/interview')
def interview():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    return render_template('interview.html')


# START INTERVIEW
@app.route('/start-interview', methods=['POST'])
def start_interview():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    category = request.form.get('category')
    difficulty = request.form.get('difficulty')
    duration = request.form.get('duration', type=int)

    if duration not in [5, 10, 15, 20]:
        flash("Please select a valid interview duration.")
        return redirect(url_for('interview'))

    if category not in INTERVIEW_QUESTIONS:
        flash("Please select a valid category.")
        return redirect(url_for('interview'))

    if difficulty not in INTERVIEW_QUESTIONS[category]:
        flash("Please select a valid difficulty.")
        return redirect(url_for('interview'))

    session['interview_category'] = category
    session['interview_difficulty'] = difficulty
    session['interview_duration'] = duration
    session['interview_end_time'] = time.time() + (duration * 60)
    session['question_index'] = 0
    session['interview_answers'] = []

    session.pop('ai_evaluations', None)
    session.pop('ai_overall_feedback', None)
    session.pop('ai_error', None)
    session.pop('saved_history_id', None)
    session.pop('history_error', None)

    return redirect(url_for('questions'))


# QUESTIONS PAGE
@app.route('/questions')
def questions():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    category = session.get('interview_category')
    difficulty = session.get('interview_difficulty')

    if category not in INTERVIEW_QUESTIONS or difficulty not in INTERVIEW_QUESTIONS[category]:
        flash("Please start a new interview.")
        return redirect(url_for('interview'))

    index = session.get('question_index', 0)
    question_list = INTERVIEW_QUESTIONS[category][difficulty]

    end_time = session.get('interview_end_time')
    if end_time is None:
        flash("Interview timer was not found. Please start again.")
        return redirect(url_for('interview'))

    remaining_seconds = max(0, int(end_time - time.time()))
    if remaining_seconds <= 0:
        flash("Time is up! Your interview is being submitted.")
        return redirect(url_for('interview_result'))

    if index >= len(question_list):
        return redirect(url_for('interview_result'))

    return render_template(
        'questions.html',
        category=category,
        difficulty=difficulty,
        question=question_list[index],
        question_number=index + 1,
        total_questions=len(question_list),
        remaining_seconds=remaining_seconds
    )


# SUBMIT ANSWER
@app.route('/submit-answer', methods=['POST'])
def submit_answer():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    category = session.get('interview_category')
    difficulty = session.get('interview_difficulty')

    if category not in INTERVIEW_QUESTIONS or difficulty not in INTERVIEW_QUESTIONS[category]:
        return redirect(url_for('interview'))

    question_list = INTERVIEW_QUESTIONS[category][difficulty]
    index = session.get('question_index', 0)

    end_time = session.get('interview_end_time')
    if end_time is None or time.time() >= end_time:
        flash("Time is up! Your interview is being submitted.")
        return redirect(url_for('interview_result'))

    if index >= len(question_list):
        return redirect(url_for('interview_result'))

    answer = request.form.get('answer', '').strip()

    if not answer:
        flash("Please write your answer.")
        return redirect(url_for('questions'))

    session['interview_answers'] = session.get('interview_answers', []) + [{
        'question': question_list[index],
        'answer': answer
    }]

    session['question_index'] = index + 1

    return redirect(url_for('questions'))


# INTERVIEW RESULT
@app.route('/interview-result')
def interview_result():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    answers = session.get('interview_answers', [])

    if not answers:
        return redirect(url_for('interview'))

    category = session.get('interview_category')
    difficulty = session.get('interview_difficulty')

    # Run AI evaluation only once
    if 'ai_evaluations' not in session and 'ai_error' not in session:

        try:
            ai_result = evaluate_interview_answers(
                answers,
                category,
                difficulty
            )

            session['ai_evaluations'] = ai_result['evaluations']
            session['ai_overall_feedback'] = ai_result.get(
                'overall_feedback',
                'Keep practising!'
            )

        except Exception as e:
            print("Gemini Evaluation Error:", str(e))
            session['ai_error'] = (
                "AI evaluation is temporarily unavailable. "
                "Please try starting a new interview."
            )

    
    # Save completed interview only once
    evaluations = session.get('ai_evaluations') or []

    if not session.get('saved_history_id'):

        try:
            history_id = save_interview_history(
                answers,
                evaluations,
                category,
                difficulty,
                session.get(
                    'ai_overall_feedback',
                    'AI evaluation unavailable. Please try again later.'
                )
            )

            session['saved_history_id'] = history_id
            session.pop('history_error', None)

        except Exception as e:
            print("Interview History Save Error:", str(e))

            session['history_error'] = (
                "Interview result is ready, but history could not be saved."
            )

    return render_template(
        'result.html',
        answers=answers,
        category=category,
        difficulty=difficulty,
        ai_evaluations=session.get('ai_evaluations'),
        ai_overall_feedback=session.get('ai_overall_feedback'),
        ai_error=session.get('ai_error'),
        history_error=session.get('history_error')
    )


# INTERVIEW HISTORY LIST
@app.route('/interview-history')
def interview_history():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    db = get_db_connection()

    if db is None:
        flash("Database connection failed!")
        return redirect(url_for('dashboard'))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, category, difficulty, total_questions,
                   total_score, average_score, created_at
            FROM interview_history
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (session['user_id'],)
        )

        history = cursor.fetchall()

    except Exception as e:
        print("History Fetch Error:", str(e))
        flash("Could not load interview history.")
        history = []

    finally:
        cursor.close()
        db.close()

    return render_template(
        'interview_history.html',
        history=history
    )


# VIEW ONE SAVED INTERVIEW
@app.route('/interview-history/<int:history_id>')
def interview_history_detail(history_id):

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    db = get_db_connection()

    if db is None:
        flash("Database connection failed!")
        return redirect(url_for('interview_history'))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT *
            FROM interview_history
            WHERE id = %s AND user_id = %s
            """,
            (history_id, session['user_id'])
        )

        record = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not record:
        flash("Interview record not found.")
        return redirect(url_for('interview_history'))

    try:
        answers = json.loads(record['answers_json'] or '[]')
        evaluations = json.loads(record['evaluations_json'] or '[]')
    except (json.JSONDecodeError, TypeError):
        answers = []
        evaluations = []

    return render_template(
        'interview_history_detail.html',
        record=record,
        answers=answers,
        ai_evaluations=evaluations,
        ai_overall_feedback=record['overall_feedback']
    )


# LOGOUT
@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out successfully.")
    return redirect(url_for('home'))


# RUN APPLICATION
if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5000, debug=True)
