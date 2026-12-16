
from flask import Flask, render_template, request, redirect, url_for, flash, session
from database import get_db_connection
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.secret_key = "interviewmate_secret_123"


# HOME PAGE
@app.route('/')
def home():
    return render_template('index.html')


# REGISTER PAGE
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
            query = """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
            """

            cursor.execute(query, (name, email, hashed_password))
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


# LOGIN PAGE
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
            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user['password'], password):

                session.clear()
                session['user_id'] = user['id']
                session['user_name'] = user['name']
                session['user_email'] = user['email']

                flash("Login successful! Welcome to InterviewMate AI.")
                return redirect(url_for('dashboard'))

            else:
                flash("Invalid email or password.")

        finally:
            cursor.close()
            db.close()

    return render_template('login.html')


# USER DASHBOARD
@app.route('/dashboard')
def dashboard():

    if 'user_id' not in session:
        flash("Please login first.")
        return redirect(url_for('login'))

    return render_template(
        'dashboard.html',
        username=session['user_name']
    )


# LOGOUT PAGE
@app.route('/logout')
def logout():

    session.clear()

    flash("You have been logged out successfully.")
    return redirect(url_for('home'))


# RUN APPLICATION
if __name__ == '__main__':
    app.run(debug=True)
