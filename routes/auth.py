import re
from datetime import timedelta
from urllib.parse import urlsplit
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from flask_login import login_user, logout_user, current_user, login_required
from sqlalchemy.exc import IntegrityError
from extensions import db, limiter
from models import User, Region, OTPCode, utcnow
from services.email_otp import issue_otp, verify_otp
from services.workflow import audit
from routes.common import dashboard_url

bp = Blueprint('auth', __name__, url_prefix='/auth')


def valid_password(password):
    return 10 <= len(password) <= 128 and bool(re.search(r'[A-Za-z]', password)) and bool(re.search(r'\d', password))


def safe_next():
    target = request.args.get('next', '')
    if target.startswith('/') and not target.startswith('//') and not urlsplit(target).netloc:
        return target
    return dashboard_url()


@bp.route('/register', methods=['GET', 'POST'])
@limiter.limit('8 per hour', methods=['POST'])
def register():
    if current_user.is_authenticated:
        return redirect(dashboard_url())
    areas = Region.query.filter_by(level='area', active=True).order_by(Region.id).all()
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        role = request.form.get('role', 'citizen')
        area = db.session.get(Region, request.form.get('area_id', type=int))
        errors = []
        if not 2 <= len(name) <= 100: errors.append('Enter a name between 2 and 100 characters.')
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or len(email) > 254: errors.append('Enter a valid email address.')
        if not valid_password(password): errors.append('Use 10–128 characters, including a letter and a number.')
        if password != request.form.get('confirm_password'): errors.append('Your passwords do not match.')
        if role not in ('citizen', 'admin'): errors.append('Choose a citizen or area admin account.')
        if not area or area.level != 'area' or not area.active: errors.append('Choose an active area.')
        if not request.form.get('terms'): errors.append('Agree to the responsible reporting guidelines.')
        if User.query.filter_by(email=email).first(): errors.append('That email is already registered. Sign in or verify your existing account.')
        if errors:
            for error in errors: flash(error, 'error')
        else:
            user = User(name=name, email=email, role=role, area_id=area.id, status='pending' if role == 'admin' else 'active')
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash('That email has already been registered.', 'error')
                return render_template('auth/register.html', areas=areas)
            session.clear()
            session['otp_user'] = user.id
            session['otp_purpose'] = 'register'
            session['otp_started'] = utcnow().timestamp()
            if issue_otp(user, 'register'):
                flash('A verification code has been sent to your email.', 'success')
            else:
                flash('Your account is saved, but email delivery is unavailable. Use Resend after the email service is restored.', 'error')
            return redirect(url_for('auth.verify'))
    return render_template('auth/register.html', areas=areas)


@bp.route('/login', methods=['GET', 'POST'])
@limiter.limit('10 per minute; 50 per hour', methods=['POST'])
def login():
    if current_user.is_authenticated:
        return redirect(dashboard_url())
    if request.method == 'POST':
        user = User.query.filter_by(email=request.form.get('email', '').strip().lower()).first()
        if not user or not user.check_password(request.form.get('password', '')):
            flash('The email or password is incorrect.', 'error')
        elif user.status == 'rejected':
            flash('This admin application was rejected. Contact the project administrator.', 'error')
        elif not user.email_verified:
            session.clear()
            session.update(otp_user=user.id, otp_purpose='register', otp_started=utcnow().timestamp())
            flash('Verify your email before signing in. Request a code below.', 'info')
            return redirect(url_for('auth.verify'))
        elif user.status != 'active':
            flash('Your email is verified. Your admin application is awaiting Super Admin approval.', 'info')
        elif user.role in ('admin', 'superadmin'):
            session.clear()
            session.update(otp_user=user.id, otp_purpose='admin_login', otp_started=utcnow().timestamp())
            if issue_otp(user, 'admin_login'):
                flash('Enter the code sent to your email to complete sign-in.', 'success')
            else:
                flash('Email delivery is unavailable. Admin sign-in requires a delivered verification code.', 'error')
            return redirect(url_for('auth.verify'))
        else:
            session.clear()
            login_user(user)
            return redirect(safe_next())
    return render_template('auth/login.html')


@bp.route('/verify', methods=['GET', 'POST'])
@limiter.limit('15 per minute', methods=['POST'])
def verify():
    user = db.session.get(User, session.get('otp_user'))
    purpose = session.get('otp_purpose')
    started = session.get('otp_started', 0)
    if not user or purpose not in ('register', 'admin_login') or utcnow().timestamp() - started > 3600:
        session.clear()
        flash('Start a new sign-in or registration to verify your email.', 'info')
        return redirect(url_for('auth.login'))
    if request.method == 'POST':
        code = request.form.get('code', '').strip()
        ok, message = verify_otp(user.id, purpose, code)
        if ok:
            if purpose == 'register':
                user.email_verified = True
                db.session.commit()
                session.clear()
                if user.role == 'admin':
                    flash('Email verified. Your admin application is awaiting Super Admin approval.', 'success')
                    return redirect(url_for('auth.login'))
                login_user(user)
                return redirect(dashboard_url())
            if user.role not in ('admin', 'superadmin') or not user.is_active:
                abort(403)
            session.clear()
            login_user(user)
            audit(user, 'Admin signed in with OTP', user.email)
            db.session.commit()
            return redirect(dashboard_url())
        flash(message, 'error')
    return render_template('auth/verify.html', user=user, purpose=purpose)


@bp.post('/resend')
@limiter.limit('1 per minute; 5 per hour')
def resend():
    user = db.session.get(User, session.get('otp_user'))
    purpose = session.get('otp_purpose')
    if not user or purpose not in ('register', 'admin_login') or utcnow().timestamp() - session.get('otp_started', 0) > 3600:
        abort(400)
    latest = OTPCode.query.filter_by(user_id=user.id, purpose=purpose).order_by(OTPCode.id.desc()).first()
    if latest and utcnow() - latest.created_at < timedelta(seconds=60):
        flash('Wait one minute between code requests.', 'info')
    elif purpose == 'admin_login' and not user.is_active:
        abort(403)
    elif issue_otp(user, purpose):
        flash('A new code has been sent. The earlier code no longer works.', 'success')
    else:
        flash('The email service is unavailable. Please try again later.', 'error')
    return redirect(url_for('auth.verify'))


@bp.post('/logout')
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('public.home'))
