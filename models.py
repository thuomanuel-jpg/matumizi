"""Database models for Matumizi."""
from datetime import date, datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()



CATEGORIES ={
    "Food & Groceries" : "#2F8F5B",
    "Matatu & transport" : "#e0A526", 
    "Airtime & data" : "#3B7DD8",
    "Rent" : "#7A4EAB",
    "Utilities" : "#17A2A2",
    "School Fees" : "#D9663A",
    "Health" : "#C2412D",
    "Entertainment" : "#D1578F",
    "Savings" : "#5E7D3A",
    "Other" : "#7B8794",
}


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    expenses = db.relationship(
        "Expense", backref="owner", cascade="all, delete-orphan", lazy=True
        )
    
    def set_password(self, password):
        self.password_hash= generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    
class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(40), nullable=False)
    note = db.Column(db.String(200), default="")
    spent_on = db.Column(db.Date, nullable=False, default=date.today, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
