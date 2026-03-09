from flask import Flask, render_template, request, redirect, session, jsonify
import sqlite3
from flask_bcrypt import Bcrypt
import numpy as np
from sklearn.linear_model import LinearRegression
import re
from datetime import date

# Import AI helper
from ai_helper import ask_ai

app = Flask(__name__)
app.secret_key = "secretkey"

bcrypt = Bcrypt(app)


# DATABASE CONNECTION
def get_db():
    return sqlite3.connect("database.db")


# CREATE TABLES
def create_tables():

    conn = get_db()

    conn.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT,
        budget REAL DEFAULT 0
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS expenses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount REAL,
        category TEXT,
        description TEXT,
        date TEXT
    )
    """)

    conn.commit()
    conn.close()


create_tables()


# EXPENSE PARSER (detect amount + category from chat)
def parse_expense(text):

    amount_match = re.search(r'(\d+(\.\d+)?)', text)

    category_match = re.search(
        r'spent\s+(\w+)|for\s+(\w+)', text, re.IGNORECASE)

    amount = None
    category = "General"

    if amount_match:
        amount = float(amount_match.group(1))

    if category_match:
        category = category_match.group(
            1) if category_match.group(1) else category_match.group(2)

    return amount, category


# HOME
@app.route("/")
def home():
    return redirect("/login")


# SIGNUP
@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        hashed = bcrypt.generate_password_hash(password).decode("utf-8")

        conn = get_db()

        conn.execute(
            "INSERT INTO users(name,email,password,budget) VALUES(?,?,?,?)",
            (name, email, hashed, 0)
        )

        conn.commit()
        conn.close()

        return redirect("/login")

    return render_template("signup.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

        conn.close()

        if user and bcrypt.check_password_hash(user[3], password):

            session["user_id"] = user[0]
            session["user_name"] = user[1]
            session["budget"] = user[4]

            return redirect("/dashboard")

        return "Invalid Login"

    return render_template("login.html")


# DASHBOARD
@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]
    budget = float(session["budget"])

    conn = get_db()

    expenses = conn.execute(
        "SELECT amount,category,description,date FROM expenses WHERE user_id=?",
        (user_id,)
    ).fetchall()

    category_data = conn.execute(
        "SELECT category,SUM(amount) FROM expenses WHERE user_id=? GROUP BY category",
        (user_id,)
    ).fetchall()

    monthly_data = conn.execute(
        "SELECT substr(date,1,7),SUM(amount) FROM expenses WHERE user_id=? GROUP BY substr(date,1,7)",
        (user_id,)
    ).fetchall()

    conn.close()

    labels = [row[0] for row in category_data]
    values = [row[1] for row in category_data]

    months = [row[0] for row in monthly_data]
    totals = [row[1] for row in monthly_data]

    total_spent = sum([e[0] for e in expenses])

    alert = None

    if total_spent > budget and budget > 0:
        alert = "Budget exceeded!"

    prediction = None

    # ML prediction
    if len(totals) >= 2:

        X = np.array(range(len(totals))).reshape(-1, 1)
        y = np.array(totals)

        model = LinearRegression()
        model.fit(X, y)

        prediction = round(model.predict([[len(totals)]])[0], 2)

    return render_template(
        "dashboard.html",
        name=session["user_name"],
        expenses=expenses,
        labels=labels,
        values=values,
        months=months,
        totals=totals,
        spent=total_spent,
        budget=budget,
        alert=alert,
        prediction=prediction
    )


# SET BUDGET
@app.route("/set_budget", methods=["POST"])
def set_budget():

    if "user_id" not in session:
        return redirect("/login")

    new_budget = request.form["budget"]

    conn = get_db()

    conn.execute(
        "UPDATE users SET budget=? WHERE id=?",
        (new_budget, session["user_id"])
    )

    conn.commit()
    conn.close()

    session["budget"] = new_budget

    return redirect("/dashboard")


# AI CHAT
@app.route("/chat", methods=["POST"])
def chat():

    if "user_id" not in session:
        return jsonify({"reply": "Please login first."})

    user_msg = request.json.get("message")

    ai = ask_ai(user_msg)

    conn = get_db()

    reply = "I didn't understand."

    if ai["action"] == "create":

        amount = ai.get("amount")
        category = ai.get("category","General")

        conn.execute(
            "INSERT INTO expenses(user_id,amount,category,description,date) VALUES(?,?,?,?,date('now'))",
            (session["user_id"], amount, category, user_msg)
        )

        conn.commit()

        reply = f"✅ Expense added: ₹{amount} for {category}"


    elif ai.get("action") == "read":

        expenses = conn.execute(
            "SELECT amount,category FROM expenses WHERE user_id=?",
            (session["user_id"],)
        ).fetchall()

        reply = "Your expenses:\n"

        for e in expenses:
            reply += f"₹{e[0]} - {e[1]}\n"


    elif ai["action"] == "delete":

        conn.execute(
            "DELETE FROM expenses WHERE id=(SELECT id FROM expenses WHERE user_id=? ORDER BY id DESC LIMIT 1)",
            (session["user_id"],)
        )

        conn.commit()

        reply = "🗑 Last expense deleted."


    elif ai["action"] == "update":

        amount = ai.get("amount")

        conn.execute(
            "UPDATE expenses SET amount=? WHERE id=(SELECT id FROM expenses WHERE user_id=? ORDER BY id DESC LIMIT 1)",
            (amount, session["user_id"])
        )

        conn.commit()

        reply = f"✏ Expense updated to ₹{amount}"


    conn.close()

    return jsonify({"reply": reply})


# LOGOUT
@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# RUN SERVER
if __name__ == "__main__":
    app.run(debug=True)