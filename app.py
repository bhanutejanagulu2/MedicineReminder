import os
from datetime import datetime, timedelta
from flask import Flask, render_template, redirect, url_for, request, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from flask_mail import Mail, Message
from apscheduler.schedulers.background import BackgroundScheduler
from passlib.hash import bcrypt
from models import db, User, Medicine, DoseSchedule, DoseLog, Appointment, CaregiverLink
from forms import RegisterForm, LoginForm, MedicineForm, AppointmentForm
from dotenv import load_dotenv

load_dotenv()  # load .env if present

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///medicine_reminder.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Mail config (use environment variables for real credentials)
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get('EMAIL_USER')
app.config['MAIL_PASSWORD'] = os.environ.get('EMAIL_PASS')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('EMAIL_USER')

db.init_app(app)
mail = Mail(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

scheduler = BackgroundScheduler()
scheduler.start()

# --- helper functions ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def send_email(to, subject, body):
    if not app.config['MAIL_USERNAME'] or not app.config['MAIL_PASSWORD']:
        app.logger.warning("Email credentials not configured; skipping email send.")
        return False
    msg = Message(subject=subject, recipients=[to], body=body)
    try:
        mail.send(msg)
        return True
    except Exception as e:
        app.logger.error("Error sending email: %s", e)
        return False

def check_and_send_reminders():
    """Run frequently (e.g., every minute) to find due reminders and send notifications."""
    with app.app_context():
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=30)
        window_end = now + timedelta(seconds=30)
        # find DoseSchedules that have next_occurrence within window and not already logged recently
        due_schedules = DoseSchedule.query.filter(DoseSchedule.next_occurrence <= window_end).all()
        for ds in due_schedules:
            user = ds.user
            # avoid duplicate notification if recently notified
            recent_log = DoseLog.query.filter_by(schedule_id=ds.id).order_by(DoseLog.timestamp.desc()).first()
            # if there is a recent log within the last 30 minutes for this scheduled time, skip
            if recent_log and abs((recent_log.timestamp - ds.next_occurrence).total_seconds()) < 60*30:
                # already handled
                # update next_occurrence if needed
                ds.update_next_occurrence()
                db.session.commit()
                continue
            # send email if configured
            subject = f"Medicine reminder: {ds.medicine.name} ({ds.medicine.dose})"
            body = f"Hi {user.name},\n\nIt's time to take your medicine:\n\n- Medicine: {ds.medicine.name}\n- Dose: {ds.medicine.dose}\n- Notes: {ds.medicine.notes or '—'}\n- Scheduled at: {ds.next_occurrence} UTC\n\nPlease mark as taken in your dashboard.\n\nRegards,\nMedicine Reminder App"
            send_email(user.email, subject, body)
            # mark a provisional log (missed/taken will be adjusted by user) - we insert a reminder log to avoid repeated emails
            log = DoseLog(schedule_id=ds.id, user_id=user.id, timestamp=ds.next_occurrence, status='reminder_sent')
            db.session.add(log)
            # compute next occurrence for schedule
            ds.update_next_occurrence()
            db.session.commit()

# schedule the job to check every minute
scheduler.add_job(func=check_and_send_reminders, trigger='interval', seconds=60, id='reminder_job')

# --- routes ---
with app.app_context():
    db.create_all()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        # check existing email
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('register'))
        hashed = bcrypt.hash(form.password.data[:72])
        u = User(name=form.name.data, email=form.email.data, password_hash=hashed)
        db.session.add(u)
        db.session.commit()
        flash('Registration successful. Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        u = User.query.filter_by(email=form.email.data).first()
        if u and bcrypt.verify(form.password.data, u.password_hash):
            login_user(u)
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    meds = Medicine.query.filter_by(user_id=current_user.id).all()
    upcoming = DoseSchedule.upcoming_for_user(current_user.id, limit=10)
    return render_template('dashboard.html', medicines=meds, upcoming=upcoming)

@app.route('/medicine/new', methods=['GET','POST'])
@login_required
def medicine_new():
    form = MedicineForm()
    if form.validate_on_submit():
        med = Medicine(
            user_id=current_user.id,
            name=form.name.data,
            dose=form.dose.data,
            notes=form.notes.data,
            is_eye_drop=form.is_eye_drop.data,
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            refills_remaining=form.refills_remaining.data
        )
        db.session.add(med)
        db.session.commit()
        # create schedule(s)
        # form.schedules is a JSON string or list of times/days; for simplicity assume one schedule with time and frequency fields
        # here we create schedules for specified times (simple).
        times = form.times.data.split(',')  # e.g., "09:00,21:00"
        for t in times:
            t = t.strip()
            hh, mm = map(int, t.split(':'))
            # compute next occurrence (UTC naive, assuming user in local timezone; you can extend)
            now = datetime.utcnow()
            next_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if next_dt < now:
                next_dt += timedelta(days=1)
            ds = DoseSchedule(
                user_id=current_user.id,
                medicine_id=med.id,
                time_of_day=t,
                next_occurrence=next_dt,
                frequency_days=form.frequency_days.data or 1
            )
            db.session.add(ds)
        db.session.commit()
        flash('Medicine added', 'success')
        return redirect(url_for('dashboard'))
    return render_template('medicine_form.html', form=form)

@app.route('/medicine/<int:mid>/take', methods=['POST'])
@login_required
def mark_taken(mid):
    med = Medicine.query.get_or_404(mid)
    schedule_id = request.form.get('schedule_id', type=int)
    ds = DoseSchedule.query.get(schedule_id) if schedule_id else None
    timestamp = datetime.utcnow()
    status = request.form.get('status', 'taken')  # 'taken' or 'missed'
    log = DoseLog(schedule_id=ds.id if ds else None, medicine_id=mid, user_id=current_user.id, timestamp=timestamp, status=status)
    db.session.add(log)
    db.session.commit()
    flash('Marked ' + status, 'success')
    return redirect(url_for('dashboard'))

@app.route('/appointments', methods=['GET','POST'])
@login_required
def appointments():
    form = AppointmentForm()
    if form.validate_on_submit():
        ap = Appointment(user_id=current_user.id, date=form.date.data, provider=form.provider.data, notes=form.notes.data)
        db.session.add(ap)
        db.session.commit()
        flash('Appointment saved', 'success')
        return redirect(url_for('appointments'))
    appts = Appointment.query.filter_by(user_id=current_user.id).order_by(Appointment.date.asc()).all()
    return render_template('appointments.html', form=form, appointments=appts)

@app.route('/caregivers', methods=['GET','POST'])
@login_required
def caregivers():
    # show current caregivers and allow adding by email
    if request.method == 'POST':
        email = request.form.get('email')
        if not email:
            flash('Provide caregiver email', 'danger')
            return redirect(url_for('caregivers'))
        caregiver_user = User.query.filter_by(email=email).first()
        if not caregiver_user:
            flash('No registered user with that email. Ask caregiver to register first.', 'danger')
            return redirect(url_for('caregivers'))
        # create link
        link = CaregiverLink(user_id=current_user.id, caregiver_id=caregiver_user.id)
        db.session.add(link)
        db.session.commit()
        flash('Caregiver linked', 'success')
    links = CaregiverLink.query.filter_by(user_id=current_user.id).all()
    return render_template('caregivers.html', links=links)

# API endpoint for upcoming reminders for client-side notifications
@app.route('/api/upcoming')
@login_required
def api_upcoming():
    upcoming = DoseSchedule.upcoming_for_user(current_user.id, limit=10)
    data = []
    for s in upcoming:
        data.append({
            'schedule_id': s.id,
            'medicine': s.medicine.name,
            'dose': s.medicine.dose,
            'next_occurrence': s.next_occurrence.isoformat()
        })
    return jsonify(data)

if __name__ == '__main__':
    app.run(debug=True)
