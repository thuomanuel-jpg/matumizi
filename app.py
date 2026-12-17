
import csv
import io
import math
import os
from datetime import date, datetime, timedelta

from flask import (Flask, Response, flash, redirect, render_template, request, url_for)

from flask_login import (LoginManager, current_user, login_required, login_user, logout_user)

from flask_wtf.csrf import CSRFProtect
from sqlalchemy import func

from models import CATEGORIES, Expense, User, db



def parse_month(value):
    
    try:
        return datetime.strptime(value, "%Y-%m").date()
    except (TypeError, ValueError):
        return date.today().replace(day=1)
    
    
def add_months(d, n):
    
    m = d.month - 1 + n
    return date(d.year + m //12, m % 12 + 1, 1)


def read_expense_form(form):
    
    errors = {}
    
    raw_amount = form.get("amount", "").strip().replace(",", "")
    amount = None
    try:
        amount = round(float(raw_amount), 2)
        if not math.isfinite(amount) or amount <= 0 or amount > 100_000_000:
            raise ValueError
    except ValueError:
        amount = None
        errors["amount"] = "Enter an amount greater than 0."
        
    category = form.get("category", "")
    if category not in CATEGORIES:
        errors["category"] = "Pick a category from the list."
        
    spent_on = None
    try:
        spent_on = datetime.strptime(form.get("spent_on", ""), "%Y-%m-%d").date()
    except ValueError:
        errors["spent_on"] = "Enter a valid date."
        
    note = form.get("note", "").strip()[:200]
    
    clean = {"amount": amount, "category": category, "spent_on": spent_on, "note": note}
    return clean, errors 


def is_safe_next(target):
    return bool(target) and target.startswith("/") and not target.startswith("//")



def create_app(test_config=None):
    app = Flask(__name__)
    os.makedirs(app.instance_path, exist_ok=True)
    
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        SQLALCHEMY_DATABASE_URI="sqlite:///" 
        + os.path.join(app.instance_path, "matumizi.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )  
    if test_config:
        app.config.update(test_config)
        
    db.init_app(app)
    CSRFProtect(app)
    
    login_manager = LoginManager(app)
    setattr(login_manager, "login_view", "login")
    login_manager.login_message = "Log in to see your expenses."
    
    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))
    
    @app.template_filter("kes")
    def kes(value):
        text = f"{value or 0:,.2f}"
        if text.endswith(".00"):
            text = text[:-3]
        return f"KES {text}"
    
    @app.context_processor
    def inject_globals():
        return{"CATEGORIES": CATEGORIES, "today": date.today().isoformat()}
    
    with app.app_context():
        db.create_all()
       
        
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            
            if not 3 <= len(username) <= 30 or not username.replace("_", "").isalnum():
                flash("Username must be 3-30 letters, numbers or underscores.", "error")
            elif len(password)<8:
                flash("Password must be at least 8 characters.", "error")
            elif User.query.filter_by(username=username).first():
                flash("That username is taken. Try another one.", "error") 
            else:
                user = User()
                setattr(user, "username", username)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                login_user(user)
                flash("Welcome! Add your first expense to get atarted.", "Success")
                return redirect(url_for("dashboard"))

            return render_template("register.html")

        return render_template("register.html")
        
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            user = User.query.filter_by(username=username).first()
            
            if user and user.check_password(password):
                login_user(user)
                target = request.args.get("next") or ""
                return redirect(target if is_safe_next(target) else url_for("dashboard"))
            flash("Wrong username or password.", "error")
            
        return render_template("login.html")
    
    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        logout_user()
        flash("You are logged out.", "success")
        return redirect(url_for("login"))
    
    
    def month_filters(start, end):
        return(
            Expense.user_id == current_user.id,
            Expense.spent_on >= start,
            Expense.spent_on < end,
        )
        
    @app.route("/")
    @login_required
    def dashboard():
        start = parse_month(request.args.get("month"))
        end = add_months(start, 1)
        
        category = request.args.get("category", "")
        if category not in CATEGORIES:
            category = ""
            
            
        rows = (
            db.session.query(Expense.category, func.sum(Expense.amount))
            .filter(*month_filters(start, end))
            .group_by(Expense.category)
            .all()
        )
        breakdown = sorted(
            ({"name": name, "total": total, "color": CATEGORIES.get(name, "#7B8794")}
             for name, total in rows),
            key=lambda item: item["total"],
            reverse=True
        )
        month_total = sum(item["total"] for item in breakdown)
        
        
        query = Expense.query.filter(*month_filters(start, end))
        if category:
            query = query.filter(Expense.category ==category)
        expenses = query.order_by(Expense.spent_on.desc(), Expense.id.desc()).all()
        
        chart = {
            "labels": [item["name"]for item in breakdown],
            "values": [round(item["total"], 2)for item in breakdown],
            "colors": [item["color"] for item in breakdown],
        }
        
        return render_template(
            "dashboard.html",
            expenses=expenses,
            breakdown=breakdown,
            chart=chart,
            month_total=month_total,
            shown_total=sum(e.amount for e in expenses),
            month_label=start.strftime("%B %Y"),
            month_value=start.strftime("%Y-%m"),
            prev_month=add_months(start, -1).strftime("%Y-%m"),
            next_month=add_months(start, 1).strftime("%Y-%m"),
            category=category,
        )
        
        
    @app.route("/expenses/new", methods=["GET", "POST"])
    @login_required
    def add_expense():
        values = {"amount": "", "category": "", "spent_on": date.today().isoformat(), "note": ""}
        errors = {}
        
        if request.method == "POST":
            clean, errors = read_expense_form(request.form)
            values = {
                "amount": request.form.get("amount", ""),
                "category": request.form.get("category", ""),
                "spent_on": request.form.get("spent_on", ""),
                "note": request.form.get("note", ""),
            }
            if not errors:
                expense = Expense()
                expense.user_id = current_user.id
                for key, value in clean.items():
                    setattr(expense, key, value)
                db.session.add(expense)
                db.session.commit()
                flash("Expenses added.", "success")
                return redirect(url_for("dashboard", month=clean["spent_on"].strftime("%Y-%m")))
            
        return render_template("expense_form.html", title="Add expense", values=values, errors=errors, editing=False)
    
    
    @app.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_expense(expense_id):
        expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()
        errors = {}
        values = {
            "amount": f"{expense.amount:g}",
            "category": expense.category,
            "spent_on": expense.spent_on.isoformat(),
            "note": expense.note or "",
        }
        
        if request.method == "POST":
            clean, errors = read_expense_form(request.form)
            values = {
                "amount": request.form.get("amount", ""),
                "category": request.form.get("category", ""),
                "spent_on": request.form.get("spent_on", ""),
                "note": request.form.get("note", ""),
            }
            if not errors:
                for key, value in clean.items():
                    setattr(expense, key, value)
                db.session.commit()
                flash("Expense updated.", "success")
                return redirect(url_for("dashboard", month=clean["spent_on"].strftime("%Y-%m")))
            
        return render_template("expense_form.html", title="Edit expense", values=values, errors=errors, editing=True)
    
    
    @app.route("/expenses/<int:expense_id>/delete", methods=["POST"])
    @login_required
    def delete_expense(expense_id):
        expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()
        month = expense.spent_on.strftime("%Y-%m")
        db.session.delete(expense)
        db.session.commit()
        flash("Expense deleted.", "success")
        return redirect(url_for("dashboard", month=month))
    
    @app.route("/expenses/csv")
    @login_required
    def export_csv():
        start = parse_month(request.args.get("month"))
        end = add_months(start, 1)
        expenses=(
            Expense.query.filter(*month_filters(start, end))
            .order_by(Expense.spent_on)
            .all()
        )
        
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Date", "Category", "Note", "Amount (KES)"])
        for e in expenses:
            writer.writerow([e.spent_on.isoformat(), e.category, e.note, f"{e.amount:.2f}"])
        
        filename = f"matumizi-{start.strftime('%Y-%m')}.csv"
        return Response(
            buffer.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
       
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404
    
    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)