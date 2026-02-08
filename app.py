import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
@login_required
def index():
    """Show portfolio of stocks"""

    # retrieving user balance
    balance = usd(db.execute(
                            "SELECT cash FROM users " \
                            "WHERE id = ? ",
                            session["user_id"]
                        )[0]["cash"])
    remaining_balance = f"Remaining Balance: {balance}"

    # retrieve the user stock details from the database
    db_portfolio = db.execute(
                            "SELECT symbol, SUM(shares) AS total_shares " \
                            "FROM stocks " \
                            "WHERE user_id = ? " \
                            "GROUP BY symbol ",
                            session["user_id"]
                        )

    # creating the details of stock with the look up data
    stock_details = []
    for details in db_portfolio:
        stock = lookup(details["symbol"])
        if stock:
            stock_details.append({
                "name": stock["name"],
                "symbol": stock["symbol"],
                "shares": details["total_shares"],
                "price": usd(stock["price"]),
                "total": usd(stock["price"] * details["total_shares"])
            })


    return render_template("index.html",
                           remaining_balance=remaining_balance,
                           stock_details=stock_details)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""
    if request.method == "POST":
        symbol = request.form.get("symbol")
        if not symbol:
            return apology("Please Provide stock symbol")

        shares = int(request.form.get("shares"))
        if not shares:
            return apology("Please provide shares")
        elif shares < 0:
            return apology("Please provide positive values")

        stock = lookup(symbol)
        if not stock:
            return apology("Stock does not exist")


        # searches for the user cash amount by Id stored in session
        user_cash = int(db.execute(
            "SELECT cash FROM users WHERE id = ?",
            session["user_id"]
        )[0]["cash"])

        # check if user has enough money
        if stock["price"] * shares > user_cash:
            return apology("Not enough funds")

        new_cash_balance = user_cash - (stock["price"] * shares)

        symbol_rows = db.execute(
            "SELECT symbol FROM stocks " \
            "WHERE user_id = ? ",
            session["user_id"]
        )

        owned_symbol = {row["symbol"] for row in symbol_rows}
        if symbol.upper() not in owned_symbol:
            try:
                db.execute("BEGIN")

                db.execute(
                    "INSERT into stocks(user_id, symbol, shares) " \
                    "VALUES (? ? ?) ",
                    session["user_id"], symbol, 0
                )

                db.execute("COMMIT")

            except:
                db.execute("ROLLBACK")
                return apology("Unable to update stocks")

        try:
            # updates transactions table to store stock details
            db.execute("BEGIN") # Starts the transaction

            # update stocks details
            db.execute(
                "UPDATE stocks " \
                "SET shares = shares + ? " \
                "WHERE user_id = ? " \
                "AND symbol = ? ",
                shares, user_id, stock["symbol"],
            )

            # updates the user's cash balance
            db.execute(
                "UPDATE users " \
                "SET cash = ? " \
                "WHERE id = ? ",
                new_cash_balance, user_id
            )

            # update transaction history
            db.execute(
                "INSERT into transactions(user_id, symbol, price, shares, action) " \
                "VALUES (?, ?, ?, ?, ?) ",
                session["user_id"], symbol, stock["price"], shares, "BUY"
            )

            db.execute("COMMIT")

        except:
            db.execute("ROLLBACK")
            return apology("Unable to update stocks")

        stock_name = f"Purchase made of: {stock["name"]}"
        message = f"Total: {usd(stock["price"] * shares)}"

        return render_template("buy.html", stock_name=stock_name, message=message)

    return render_template("buy.html")

@app.route("/history")
@login_required
def history():
    """Show history of transactions"""
    return apology("TODO")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 403)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method == "POST":
        symbol = request.form.get("symbol")
        if not symbol:
            return apology("Please Provide a Stock Symbol")

        if not quote:
            return apology("Stock Symbol does not exist")

        quote = lookup(symbol)
        quote_name = quote["name"]
        quote_symbol = quote["symbol"]
        quote_price = usd(quote["price"])
        return render_template("quoted.html", name=quote_name, symbol=quote_symbol, price=quote_price)

    return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method == "POST":
        username = request.form.get("username")
        if not username:
            return apology("Please input a username")

        password = request.form.get("password")
        if not password:
            return apology("Please input a password")

        confirmation = request.form.get("confirmation")
        if not confirmation:
            return apology("Please input confirmation password")
        elif confirmation != password:
            return apology("Passwords do not match")

        hashed_password = generate_password_hash(password)

        try:
            db.execute(
                "INSERT into users (username, hash) VALUES (?, ?)",
                username, hashed_password
            )
            return render_template("login.html")
        except:
            return apology("Username Already Exists")


    return render_template("register.html")
    # return apology("TODO")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    if request.method == "POST":
        symbol = request.form.get("symbol")
        if not symbol:
            return apology("Please Provide stock symbol")

        shares = int(request.form.get("shares"))
        if not shares:
            return apology("Please provide shares")
        elif shares < 0:
            return apology("Please provide positive values")

        stock = lookup(symbol)
        if not stock:
            return apology("Stock does not exist")

        # request from data base, the user's stocks owned
        symbol_rows = db.execute(
            "SELECT symbol FROM stocks " \
            "WHERE user_id = ? ",
            session["user_id"]
        )

        # request from data base the user shares total
        user_shares = db.execute(
            "SELECT SUM(shares) as total_shares " \
            "FROM transactions " \
            "WHERE symbol = ? " \
            "AND user_id = ? ",
            symbol, session["user_id"]
        )

        total_shares = user_shares[0]["total_shares"] or 0

        # check to see if user owns the shares
        owned_symbol = {row["symbol"] for row in symbol_rows}
        if symbol.upper() not in owned_symbol:
            return apology(f"You do not own the stock: {stock["name"]}/{stock["symbol"]}")

        # check to see if the user has enough shares to sell
        if shares > total_shares:
            return apology(f"You do not have enough share for the company: {stock["name"]}/{stock["symbol"]}")

        # updates user stock details
        sell_amount = stock["price"] * shares

        try:
            db.execute("BEGIN") # Starts the transaction

            db.execute(
                "UPDATE users " \
                "SET cash = cash + ? " \
                "WHERE id = ? ",
                sell_amount, session["user_id"]
            )

            # update stocks details
            db.execute(
                "UPDATE stocks " \
                "SET shares = shares - ? " \
                "WHERE user_id = ? " \
                "AND symbol = ?",
                shares, session["user_id"],  symbol
            )

            # update transaction history
            db.execute(
                "INSERT into transactions(user_id, symbol, price, shares, action) " \
                "VALUES (?, ?, ?, ?, ?) ",
                session["user_id"], symbol, stock["price"], shares, "SELL"
            )

            db.execute("COMMIT")
        except:
            db.execute("ROLLBACK")
            return apology("Unable to update stocks")

        # displays the details regarding the sale
        stock_message = f"Sold stock {stock["name"]} : {stock["symbol"]}"
        stock_amount = f"Total share: {shares} value: {usd(sell_amount)}"

        return render_template("sell.html",
                            stock_message=stock_message,
                            stock_amount=stock_amount)

    return render_template("sell.html")
