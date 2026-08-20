# Personal Expense Tracker (Web App)

A simple web app built with **Flask (Python)** + **SQLite** + plain **HTML/CSS/JS** (Chart.js for graphs).
No frameworks like React — just enough to be easy to read as a beginner.

## Files

```
expense_tracker/
├── app.py                 # All backend logic (routes, database, calculations)
├── requirements.txt       # Python packages needed
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── register.html
│   └── dashboard.html
└── static/
    ├── style.css
    └── script.js
```

**Locally**, a `expense_tracker.db` SQLite file is created automatically the first time you run
the app — this is what makes your data persist even after closing and reopening the app.

**In production (e.g. Render)**, set a `DATABASE_URL` environment variable pointing at a
PostgreSQL database and the app will use that instead automatically. This matters because most
hosts (including Render's free tier) wipe local files like SQLite `.db` files on every restart or
redeploy — a real database keeps your data safe.

## How to run it locally

1. Install Python 3 if you don't have it (python.org).
2. Open a terminal in the `expense_tracker` folder.
3. Install the dependencies:
   ```
   pip install -r requirements.txt
   ```
4. Run the app:
   ```
   python app.py
   ```
5. Open your browser to **http://127.0.0.1:5000**
6. Register an account, log in, and start adding transactions.

Stop the server with `Ctrl+C`. Run `python app.py` again later — your data is still there.

## How each requirement is met

- **User accounts + validated input** — `/register` and `/login` routes, `validate_transaction()`
  in `app.py` checks type, category, amount (>0, numeric), and date (valid, not in the future).
  Bad input returns a clear error message instead of crashing or saving.
- **Data persists after restart** — everything is saved in `expense_tracker.db` (SQLite file on disk).
- **Edit / delete / find / filter** — the Transactions table has Edit/Delete buttons, and a filter
  bar (type, category, date range, text search) above it.
- **Monthly income/expense/balance/savings rate/category spending** — `/api/summary`.
- **Abnormal spending detection** — `/api/abnormal` compares this month's category spending to the
  average of the last 6 months and flags anything 50%+ above average.
- **Spending prediction** — `/api/predict` projects the full month's spending from your current pace,
  blended with recent months' averages.
- **Suggested category budgets** — `/api/suggest` looks at recent spending trends and your savings
  goal (set it in the "Suggested Category Budgets" card) to propose a budget per category.
- **What-if simulator** — `/api/whatif` estimates the effect of a hypothetical expense on your
  balance and savings rate without saving anything.
- **Reports/charts** — `/api/report` + Chart.js draw a pie chart (spending by category) and a line
  chart (spending over time) for any date range you pick.

## Deploying it online (Render, with a real database)

1. Push this folder to a GitHub repository.
2. On [Render.com](https://render.com): click **New → PostgreSQL**. Give it any name, choose the
   free plan, and create it. Once it's ready, copy the **Internal Database URL** shown on its page.
3. Click **New → Web Service** and connect your GitHub repo. Fill in:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
4. Under **Environment** for the web service, add two environment variables:
   - `DATABASE_URL` → paste the Internal Database URL you copied in step 2
   - `SECRET_KEY` → any long random string (this keeps login sessions secure)
5. Deploy. Render will install the requirements, connect to Postgres, and create the tables
   automatically the first time the app starts (see `db.create_all()` in `app.py`).

Because the data now lives in a real Postgres database instead of a local file, it will still be
there after Render restarts or redeploys your service.

**Note on Render's free Postgres:** free-tier databases on Render currently expire after 30 days
unless upgraded to a paid plan — check Render's current pricing page before relying on it long-term.

## Notes for extending it later

- Categories are defined as simple Python lists near the top of `app.py` — edit those to add more.
- The abnormal-spending threshold (currently 1.5x = 50% over average) is the
  `THRESHOLD_MULTIPLIER` constant in `app.py`.
- The prediction blend (70% current pace / 30% historical average) can be tuned in `predict_spending()`.
