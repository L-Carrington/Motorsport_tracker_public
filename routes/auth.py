from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from models import User
from extensions import db

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        #Check if in user table
        user = User.query.filter_by(Username=username).first()

        if user and user.check_password(password):
            #If valid credentials store user info in session
            session['user_id'] = user.UserID
            session['username'] = user.Username
            return redirect(url_for('main.index'))

        #Display error if invalid
        flash('Invalid credentials.', 'error')

    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        #Check if username is taken
        if User.query.filter_by(Username=username).first():
            flash('Username already taken.', 'error')
        else:
            #Create the user with a hashed password
            user = User(Username=username)
            user.set_password(password) 
            db.session.add(user)
            db.session.commit()  #Write to database

            #Log the user in
            session['user_id'] = user.UserID
            session['username'] = user.Username
            return redirect(url_for('main.index'))

    return render_template('auth/register.html')


@auth_bp.route('/logout')
def logout():

    session.clear()
    return redirect(url_for('main.index'))
