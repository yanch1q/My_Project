from datetime import date, timedelta
from flask import Flask, render_template, request, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ecohabit.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'super-secret-key-change-this-in-production'

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nickname = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)  # Хеш пароля
    points = db.Column(db.Integer, default=0)
    habits = db.relationship('Habit', backref='owner', lazy=True)
    badges = db.relationship('Badge', backref='owner', lazy=True)


class Habit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), default='Екологія')
    color = db.Column(db.String(20), default='#2ecc71')
    logs = db.relationship('HabitLog', backref='habit', lazy=True, cascade="all, delete-orphan")


class HabitLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    habit_id = db.Column(db.Integer, db.ForeignKey('habit.id'), nullable=False)
    log_date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.Boolean, default=True)


class Badge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    earned_date = db.Column(db.Date, default=date.today)


def calculate_streak(habit_id):
    logs = HabitLog.query.filter_by(habit_id=habit_id, status=True) \
        .order_by(HabitLog.log_date.desc()).all()
    if not logs:
        return 0

    today = date.today()
    streak = 0
    check_date = today

    latest_date = logs[0].log_date
    if latest_date < today - timedelta(days=1):
        return 0

    log_dates = {log.log_date for log in logs}
    while check_date in log_dates:
        streak += 1
        check_date -= timedelta(days=1)

    return streak


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        nickname = request.form.get('nickname')
        email = request.form.get('email')
        password = request.form.get('password')

        user_exists = User.query.filter_by(email=email).first()
        if user_exists:
            return render_template('register.html', error="Користувач із таким Email вже існує!")

        hashed_password = generate_password_hash(password)
        new_user = User(nickname=nickname, email=email, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()

        session['user_id'] = new_user.id
        return redirect(url_for('index'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error="Неправильний Email або пароль!")

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('login'))

@app.route('/')
def index():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    user = User.query.get(user_id)
    today = date.today()
    habits = Habit.query.filter_by(user_id=user.id).all()

    habits_data = []
    for habit in habits:
        done_today = HabitLog.query.filter_by(
            habit_id=habit.id,
            log_date=today,
            status=True
        ).first() is not None

        habits_data.append({
            'id': habit.id,
            'title': habit.title,
            'category': habit.category,
            'color': habit.color,
            'streak': calculate_streak(habit.id),
            'done_today': done_today
        })

    return render_template('index.html', user=user, habits=habits_data)


@app.route('/add_habit', methods=['POST'])
def add_habit():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    title = request.form.get('title')
    category = request.form.get('category', 'Екологія')
    color = request.form.get('color', '#2ecc71')

    if title:
        new_habit = Habit(title=title, category=category, color=color, user_id=user_id)
        db.session.add(new_habit)
        db.session.commit()

    return redirect(url_for('index'))


@app.route('/toggle_habit/<int:habit_id>')
def toggle_habit(habit_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    today = date.today()
    log = HabitLog.query.filter_by(habit_id=habit_id, log_date=today).first()
    user = User.query.get(user_id)

    if log:
        db.session.delete(log)
        user.points = max(0, user.points - 10)
    else:
        new_log = HabitLog(habit_id=habit_id, log_date=today, status=True)
        db.session.add(new_log)
        user.points += 10

        if calculate_streak(habit_id) + 1 >= 7:
            badge_title = "Еко-Воїн (7 днів)"
            existing_badge = Badge.query.filter_by(user_id=user.id, title=badge_title).first()
            if not existing_badge:
                db.session.add(Badge(user_id=user.id, title=badge_title))

    db.session.commit()
    return redirect(url_for('index'))


@app.route('/delete_habit/<int:habit_id>')
def delete_habit(habit_id):
    if not session.get('user_id'):
        return redirect(url_for('login'))

    habit = Habit.query.get_or_404(habit_id)
    db.session.delete(habit)
    db.session.commit()
    return redirect(url_for('index'))


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)