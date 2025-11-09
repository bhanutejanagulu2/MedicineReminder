from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, BooleanField, TextAreaField, IntegerField, DateField
from wtforms.validators import DataRequired, Email, Length, Optional

class RegisterForm(FlaskForm):
    name = StringField('Full name', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('Register')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class MedicineForm(FlaskForm):
    name = StringField('Medicine name', validators=[DataRequired()])
    dose = StringField('Dose (e.g., 1 pill, 2 drops)', validators=[DataRequired()])
    notes = TextAreaField('Notes', validators=[Optional()])
    is_eye_drop = BooleanField('Is eye drop?')
    start_date = DateField('Start date', validators=[Optional()])
    end_date = DateField('End date', validators=[Optional()])
    times = StringField('Times (comma separated, 24h e.g., 09:00,21:00)', validators=[DataRequired()])
    frequency_days = IntegerField('Repeat every N days', default=1, validators=[Optional()])
    refills_remaining = IntegerField('Refills remaining', default=0, validators=[Optional()])
    submit = SubmitField('Save')

class AppointmentForm(FlaskForm):
    date = DateField('Date', validators=[DataRequired()])
    provider = StringField('Provider', validators=[Optional()])
    notes = TextAreaField('Notes', validators=[Optional()])
    submit = SubmitField('Save')
