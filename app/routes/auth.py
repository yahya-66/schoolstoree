from flask import Blueprint, render_template, redirect, url_for, flash, abort
from flask_login import login_user, logout_user, login_required, current_user
from app.models.user import User
from app.forms import LoginForm

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    abort(404)


def _staff_home(user: User) -> str:
    if user.role == User.ROLE_MANAGER:
        return url_for('admin.dashboard')
    if user.role == User.ROLE_CASHIER:
        return url_for('admin.orders')
    return url_for('admin.dashboard')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(_staff_home(current_user))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if (
            user
            and user.role in User.STAFF_ROLES
            and user.check_password(form.password.data)
        ):
            login_user(user, remember=form.remember.data)
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(_staff_home(user))
        flash('Invalid email or password.', 'danger')

    return render_template('auth/login.html', form=form, title='Log In')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('shop.index'))
