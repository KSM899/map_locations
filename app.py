import os
import json
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory
from ldap3 import Server, Connection, ALL, SIMPLE, SUBTREE
from functools import wraps
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = os.urandom(32)

# Active Directory Configuration from .env
AD_SERVER = os.getenv('AD_SERVER', '192.5.5.16')
AD_DOMAIN = os.getenv('AD_DOMAIN', 'abdc.local')
AD_BASE_DN = 'DC=' + ',DC='.join(AD_DOMAIN.split('.'))


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def authenticate_ad(username, password):
    """Authenticate user against Active Directory via LDAP."""
    server = Server(AD_SERVER, port=389, get_info=ALL, use_ssl=False, connect_timeout=10)

    # Use SIMPLE bind with UPN format (username@domain)
    ad_user = f'{username}@{AD_DOMAIN}'
    try:
        conn = Connection(
            server,
            user=ad_user,
            password=password,
            authentication=SIMPLE,
            auto_bind=True,
            read_only=True,
            receive_timeout=10
        )

        # Search for user details
        display_name = username
        email = ''
        conn.search(
            search_base=AD_BASE_DN,
            search_filter=f'(sAMAccountName={username})',
            search_scope=SUBTREE,
            attributes=['displayName', 'mail', 'memberOf', 'department', 'title']
        )
        if conn.entries:
            entry = conn.entries[0]
            display_name = str(entry.displayName) if entry.displayName else username
            email = str(entry.mail) if entry.mail else ''

        conn.unbind()
        return {
            'success': True,
            'username': username,
            'displayName': display_name,
            'email': email
        }

    except Exception as e:
        error_msg = str(e)
        if 'invalidCredentials' in error_msg or '52e' in error_msg:
            return {'success': False, 'error': 'Invalid username or password'}
        elif 'connect' in error_msg.lower() or 'socket' in error_msg.lower():
            return {'success': False, 'error': 'Cannot reach Active Directory server'}
        else:
            return {'success': False, 'error': f'Authentication failed: {error_msg}'}


@app.route('/')
def index():
    if 'user' in session:
        return redirect(url_for('map_page'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        if 'user' in session:
            return redirect(url_for('map_page'))
        return render_template('login.html', error=None)

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')

    if not username or not password:
        return render_template('login.html', error='Please enter both username and password')

    result = authenticate_ad(username, password)

    if result['success']:
        session['user'] = result['username']
        session['displayName'] = result['displayName']
        session['email'] = result.get('email', '')
        return redirect(url_for('map_page'))
    else:
        return render_template('login.html', error=result['error'])


@app.route('/map')
@login_required
def map_page():
    return render_template('map.html',
                           user=session.get('displayName', session.get('user')),
                           email=session.get('email', ''))


@app.route('/data.json')
@login_required
def data_json():
    return send_from_directory('.', 'data.json')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
