"""
Personal Expense Tracker - Flask Web App
=========================================
A beginner-friendly web app for tracking income and expenses.

Storage:
    - Locally, it uses a SQLite file (expense_tracker.db) automatically.
    - On Render (or anywhere else), set a DATABASE_URL environment variable
      pointing at a PostgreSQL database, and it will use that instead.
      This is what makes your data survive redeploys/restarts in production.

Run it with:
    python app.py

Then open http://127.0.0.1:5000 in your browser.
"""

from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime, date
import calendar

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-real-deployment")

# ---------------------------------------------------------------------------
# DATABASE CONFIG
# ---------------------------------------------------------------------------
# Render (and most hosts) provide the Postgres connection string as DATABASE_URL.
# Older-style URLs start with "postgres://", but SQLAlchemy needs "postgresql://".
database_url = os.environ.get("DATABASE_URL")
if database_url:
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url
else:
    # Falls back to a local SQLite file for development on your own computer.
    db_path = os.path.join(os.path.dirname(__file__), "expense_tracker.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# Categories the user can choose from
EXPENSE_CATEGORIES = ["Food", "Transport", "Housing", "Entertainment", "Utilities",
                       "Health", "Shopping", "Education", "Other"]
INCOME_CATEGORIES = ["Salary", "Allowance", "Gift", "Freelance", "Other"]


# ---------------------------------------------------------------------------
# DATABASE MODELS
# ---------------------------------------------------------------------------

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    savings_goal = db.Column(db.Float, default=0)


class Transaction(db.Model):
    __tablename__ = "transactions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # 'income' or 'expense'
    category = db.Column(db.String(80), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(255))
    date = db.Column(db.String(10), nullable=False)  # stored as 'YYYY-MM-DD' text

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "category": self.category,
            "amount": self.amount,
            "description": self.description,
            "date": self.date,
        }


with app.app_context():
    db.create_all()


# ---------------------------------------------------------------------------
# LOGIN HELPERS
# ---------------------------------------------------------------------------

def current_user_id():
    return session.get("user_id")


def login_required(view_func):
    """A simple decorator that redirects to the login page if not logged in."""
    def wrapper(*args, **kwargs):
        if current_user_id() is None:
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


# ---------------------------------------------------------------------------
# AUTH ROUTES
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if current_user_id():
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if len(username) < 3:
            error = "Username must be at least 3 characters."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif User.query.filter_by(username=username).first():
            error = "That username is already taken."
        else:
            user = User(username=username, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            return redirect(url_for("login"))
    return render_template("register.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session["user_id"] = user.id
            session["username"] = user.username
            return redirect(url_for("dashboard"))
        else:
            error = "Incorrect username or password."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# DASHBOARD (main page)
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        username=session.get("username"),
        expense_categories=EXPENSE_CATEGORIES,
        income_categories=INCOME_CATEGORIES,
    )


# ---------------------------------------------------------------------------
# VALIDATION HELPER
# ---------------------------------------------------------------------------

def validate_transaction(data):
    """Returns (is_valid, error_message_or_None, cleaned_data_or_None)."""
    t_type = data.get("type", "").strip().lower()
    category = data.get("category", "").strip()
    amount_raw = data.get("amount", "")
    description = data.get("description", "").strip()
    date_raw = data.get("date", "").strip()

    if t_type not in ("income", "expense"):
        return False, "Transaction type must be 'income' or 'expense'.", None

    if not category:
        return False, "Category is required.", None

    try:
        amount = float(amount_raw)
    except (TypeError, ValueError):
        return False, "Amount must be a valid number.", None
    if amount <= 0:
        return False, "Amount must be greater than zero.", None

    try:
        parsed_date = datetime.strptime(date_raw, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return False, "Date must be a valid date (YYYY-MM-DD).", None
    if parsed_date > date.today():
        return False, "Date cannot be in the future.", None

    return True, None, {
        "type": t_type,
        "category": category,
        "amount": round(amount, 2),
        "description": description,
        "date": date_raw,
    }


# ---------------------------------------------------------------------------
# TRANSACTION API (add / list / update / delete / filter)
# ---------------------------------------------------------------------------

@app.route("/api/transactions", methods=["GET"])
@login_required
def get_transactions():
    """Returns transactions, optionally filtered by type, category, date range, or search text."""
    query = Transaction.query.filter_by(user_id=current_user_id())

    t_type = request.args.get("type")
    category = request.args.get("category")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    search = request.args.get("search")

    if t_type in ("income", "expense"):
        query = query.filter(Transaction.type == t_type)
    if category:
        query = query.filter(Transaction.category == category)
    if start_date:
        query = query.filter(Transaction.date >= start_date)
    if end_date:
        query = query.filter(Transaction.date <= end_date)
    if search:
        like = f"%{search}%"
        query = query.filter(db.or_(Transaction.description.ilike(like), Transaction.category.ilike(like)))

    rows = query.order_by(Transaction.date.desc(), Transaction.id.desc()).all()
    return jsonify([r.to_dict() for r in rows])


@app.route("/api/transactions", methods=["POST"])
@login_required
def add_transaction():
    is_valid, error, clean = validate_transaction(request.json or {})
    if not is_valid:
        return jsonify({"error": error}), 400

    tx = Transaction(user_id=current_user_id(), **clean)
    db.session.add(tx)
    db.session.commit()
    return jsonify({"message": "Transaction added."}), 201


@app.route("/api/transactions/<int:tx_id>", methods=["PUT"])
@login_required
def update_transaction(tx_id):
    is_valid, error, clean = validate_transaction(request.json or {})
    if not is_valid:
        return jsonify({"error": error}), 400

    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user_id()).first()
    if not tx:
        return jsonify({"error": "Transaction not found."}), 404

    tx.type = clean["type"]
    tx.category = clean["category"]
    tx.amount = clean["amount"]
    tx.description = clean["description"]
    tx.date = clean["date"]
    db.session.commit()
    return jsonify({"message": "Transaction updated."})


@app.route("/api/transactions/<int:tx_id>", methods=["DELETE"])
@login_required
def delete_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user_id()).first()
    if not tx:
        return jsonify({"error": "Transaction not found."}), 404
    db.session.delete(tx)
    db.session.commit()
    return jsonify({"message": "Transaction deleted."})


# ---------------------------------------------------------------------------
# ANALYTICS HELPERS
# ---------------------------------------------------------------------------

def month_bounds(year, month):
    first = date(year, month, 1)
    last_day = calendar.monthrange(year, month)[1]
    last = date(year, month, last_day)
    return first.isoformat(), last.isoformat(), last_day


def get_month_transactions(user_id, year, month):
    start, end, _ = month_bounds(year, month)
    return Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.date >= start,
        Transaction.date <= end,
    ).all()


@app.route("/api/summary")
@login_required
def summary():
    """Monthly income, expenditure, balance, savings rate, and category breakdown."""
    year = int(request.args.get("year", date.today().year))
    month = int(request.args.get("month", date.today().month))

    rows = get_month_transactions(current_user_id(), year, month)

    income = sum(r.amount for r in rows if r.type == "income")
    expense = sum(r.amount for r in rows if r.type == "expense")
    balance = income - expense
    savings_rate = (balance / income * 100) if income > 0 else 0

    category_spending = {}
    for r in rows:
        if r.type == "expense":
            category_spending[r.category] = category_spending.get(r.category, 0) + r.amount

    return jsonify({
        "income": round(income, 2),
        "expense": round(expense, 2),
        "balance": round(balance, 2),
        "savings_rate": round(savings_rate, 2),
        "category_spending": {k: round(v, 2) for k, v in category_spending.items()},
    })


@app.route("/api/abnormal")
@login_required
def abnormal_spending():
    """Flags categories where this month's spending is much higher than the
    average of the previous months (a simple historical-limit check)."""
    today = date.today()
    user_id = current_user_id()

    history = {}  # category -> list of monthly totals
    y, m = today.year, today.month
    for _ in range(6):
        m -= 1
        if m == 0:
            m = 12
            y -= 1
        rows = get_month_transactions(user_id, y, m)
        month_cats = {}
        for r in rows:
            if r.type == "expense":
                month_cats[r.category] = month_cats.get(r.category, 0) + r.amount
        for cat, amt in month_cats.items():
            history.setdefault(cat, []).append(amt)

    current_rows = get_month_transactions(user_id, today.year, today.month)
    current_cats = {}
    for r in current_rows:
        if r.type == "expense":
            current_cats[r.category] = current_cats.get(r.category, 0) + r.amount

    THRESHOLD_MULTIPLIER = 1.5  # flag if 50% above historical average
    alerts = []
    for cat, amt in current_cats.items():
        past = history.get(cat, [])
        if len(past) >= 2:
            avg = sum(past) / len(past)
            if avg > 0 and amt > avg * THRESHOLD_MULTIPLIER:
                alerts.append({
                    "category": cat,
                    "current_spending": round(amt, 2),
                    "historical_average": round(avg, 2),
                    "percent_over": round((amt / avg - 1) * 100, 1),
                })
    return jsonify(alerts)


@app.route("/api/predict")
@login_required
def predict_spending():
    """Predicts this month's total spending based on how much has been spent
    so far this month, scaled up to a full month (simple linear projection),
    with a light influence from the average of past months."""
    today = date.today()
    user_id = current_user_id()

    _, _, days_in_month = month_bounds(today.year, today.month)
    days_elapsed = today.day

    current_rows = get_month_transactions(user_id, today.year, today.month)
    spent_so_far = sum(r.amount for r in current_rows if r.type == "expense")

    linear_projection = (spent_so_far / days_elapsed) * days_in_month if days_elapsed > 0 else 0

    past_totals = []
    y, m = today.year, today.month
    for _ in range(3):
        m -= 1
        if m == 0:
            m = 12
            y -= 1
        rows = get_month_transactions(user_id, y, m)
        total = sum(r.amount for r in rows if r.type == "expense")
        if total > 0:
            past_totals.append(total)

    if past_totals:
        past_avg = sum(past_totals) / len(past_totals)
        prediction = 0.7 * linear_projection + 0.3 * past_avg
    else:
        prediction = linear_projection

    return jsonify({
        "spent_so_far": round(spent_so_far, 2),
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "predicted_month_total": round(prediction, 2),
    })


@app.route("/api/suggest")
@login_required
def suggest_budgets():
    """Suggests a spending target per category based on the trend of the last
    3 months and the user's savings goal, so total suggested spending leaves
    room for the goal."""
    today = date.today()
    user_id = current_user_id()

    user = User.query.get(user_id)
    savings_goal = user.savings_goal if user else 0

    cat_totals = {}
    y, m = today.year, today.month
    for _ in range(3):
        m -= 1
        if m == 0:
            m = 12
            y -= 1
        rows = get_month_transactions(user_id, y, m)
        for r in rows:
            if r.type == "expense":
                cat_totals.setdefault(r.category, []).append(r.amount)

    income_totals = []
    y, m = today.year, today.month
    for _ in range(3):
        m -= 1
        if m == 0:
            m = 12
            y -= 1
        rows = get_month_transactions(user_id, y, m)
        income_totals.append(sum(r.amount for r in rows if r.type == "income"))
    avg_income = sum(income_totals) / len(income_totals) if income_totals else 0

    cat_avgs = {cat: sum(vals) / len(vals) for cat, vals in cat_totals.items()}
    total_avg_spend = sum(cat_avgs.values())
    available_for_spending = max(avg_income - savings_goal, 0)

    suggestions = []
    if total_avg_spend > 0 and available_for_spending > 0:
        scale = available_for_spending / total_avg_spend
        for cat, avg in cat_avgs.items():
            suggestions.append({
                "category": cat,
                "recent_average": round(avg, 2),
                "suggested_budget": round(avg * min(scale, 1), 2),
            })
    else:
        for cat, avg in cat_avgs.items():
            suggestions.append({"category": cat, "recent_average": round(avg, 2), "suggested_budget": round(avg, 2)})

    suggestions.sort(key=lambda s: -s["recent_average"])
    return jsonify({
        "savings_goal": savings_goal,
        "average_income": round(avg_income, 2),
        "suggestions": suggestions,
    })


@app.route("/api/savings-goal", methods=["POST"])
@login_required
def set_savings_goal():
    data = request.json or {}
    try:
        goal = float(data.get("savings_goal", 0))
        if goal < 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "Savings goal must be a non-negative number."}), 400

    user = User.query.get(current_user_id())
    user.savings_goal = goal
    db.session.commit()
    return jsonify({"message": "Savings goal updated."})


@app.route("/api/whatif", methods=["POST"])
@login_required
def whatif():
    """Simulates adding a hypothetical expense and shows the impact on this
    month's balance and savings rate, WITHOUT actually saving it."""
    data = request.json or {}
    try:
        amount = float(data.get("amount", 0))
        if amount <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "Amount must be a positive number."}), 400

    category = data.get("category", "Other").strip() or "Other"
    today = date.today()
    user_id = current_user_id()

    rows = get_month_transactions(user_id, today.year, today.month)
    user = User.query.get(user_id)

    income = sum(r.amount for r in rows if r.type == "income")
    expense = sum(r.amount for r in rows if r.type == "expense")

    current_balance = income - expense
    current_savings_rate = (current_balance / income * 100) if income > 0 else 0

    new_expense = expense + amount
    new_balance = income - new_expense
    new_savings_rate = (new_balance / income * 100) if income > 0 else 0

    savings_goal = user.savings_goal if user else 0

    return jsonify({
        "category": category,
        "hypothetical_amount": round(amount, 2),
        "current_balance": round(current_balance, 2),
        "projected_balance": round(new_balance, 2),
        "current_savings_rate": round(current_savings_rate, 2),
        "projected_savings_rate": round(new_savings_rate, 2),
        "would_meet_savings_goal": round(new_balance, 2) >= round(savings_goal, 2),
    })


@app.route("/api/report")
@login_required
def report():
    """Chart data: total spending per category within a date range."""
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    if not start_date or not end_date:
        return jsonify({"error": "start_date and end_date are required (YYYY-MM-DD)."}), 400

    rows = Transaction.query.filter(
        Transaction.user_id == current_user_id(),
        Transaction.type == "expense",
        Transaction.date >= start_date,
        Transaction.date <= end_date,
    ).order_by(Transaction.date).all()

    by_category = {}
    for r in rows:
        by_category[r.category] = by_category.get(r.category, 0) + r.amount

    by_date = {}
    for r in rows:
        by_date[r.date] = by_date.get(r.date, 0) + r.amount

    return jsonify({
        "by_category": {k: round(v, 2) for k, v in by_category.items()},
        "by_date": {k: round(v, 2) for k, v in sorted(by_date.items())},
    })


if __name__ == "__main__":
    app.run(debug=True)
