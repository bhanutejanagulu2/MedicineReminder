from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta

db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120))
    email = db.Column(db.String(200), unique=True, index=True)
    password_hash = db.Column(db.String(255))
    # relationships
    medicines = db.relationship('Medicine', backref='user', lazy=True)
    dose_schedules = db.relationship('DoseSchedule', backref='user', lazy=True)

    # flask-login compatibility
    def get_id(self):
        return str(self.id)
    @property
    def is_active(self): return True
    @property
    def is_authenticated(self): return True
    @property
    def is_anonymous(self): return False

class Medicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    name = db.Column(db.String(200))
    dose = db.Column(db.String(100))
    notes = db.Column(db.Text, nullable=True)
    is_eye_drop = db.Column(db.Boolean, default=False)
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    refills_remaining = db.Column(db.Integer, default=0)
    schedules = db.relationship('DoseSchedule', backref='medicine', lazy=True)
    logs = db.relationship('DoseLog', backref='medicine', lazy=True)

class DoseSchedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicine.id'))
    time_of_day = db.Column(db.String(10))  # "09:00" etc.
    frequency_days = db.Column(db.Integer, default=1)  # every N days
    next_occurrence = db.Column(db.DateTime, nullable=True)
    # convenience method to advance next_occurrence
    def update_next_occurrence(self):
        if not self.next_occurrence:
            from datetime import datetime
            self.next_occurrence = datetime.utcnow()
        else:
            self.next_occurrence = self.next_occurrence + timedelta(days=self.frequency_days)
    @staticmethod
    def upcoming_for_user(user_id, limit=10):
        return DoseSchedule.query.filter_by(user_id=user_id).order_by(DoseSchedule.next_occurrence.asc()).limit(limit).all()

class DoseLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey('dose_schedule.id'), nullable=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicine.id'), nullable=True)
    user_id = db.Column(db.Integer)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(50))  # "taken", "missed", "reminder_sent"

class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    date = db.Column(db.DateTime)
    provider = db.Column(db.String(200))
    notes = db.Column(db.Text)

class CaregiverLink(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)         # owner (patient)
    caregiver_id = db.Column(db.Integer)   # caregiver's user id
