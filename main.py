import datetime
import hashlib
import json
import secrets
import traceback

import mysql.connector
from flask import Flask, request, jsonify, make_response, render_template
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from mysql.connector import pooling

# Flask app initialization
app = Flask(__name__)
CORS(app)
socketio = SocketIO(app,cors_allowed_origins="*")
port= 8080



#Websocket Connections
user_connections = {}

# Utility functions
def get_SHA256(data): #for session id
    return hashlib.sha256(data).hexdigest()

def get_SHA512(data): #for password hashing
    return hashlib.sha512(data.encode()).hexdigest()


@app.route('/')
def index():
    return render_template('main.html')


# API route
@app.route('/api/login', methods=['POST'])
def login():
    try:
        data = request.json
        required_fields = ['username', 'password']
        if not all(data.get(field) for field in required_fields):
            return {"status": 2, "message": "Fields missing"}, 400

        if not check_existing_user(data['username']):
            return {"status": 1, "message": "Account does not exist"}, 409
        else:
            id,passhash=get_id_pass(data['username'])
            if passhash and id:
                temp_hash=get_SHA512(data['password'])
                if temp_hash == passhash:
                    # print("check reached")
                    token = generate_session_hash(id)
                    temp={"status": 0, "message": "Login successful"}
                    resp = make_response(temp)
                    resp.set_cookie("session_token", token, httponly=False, secure=False)
                    return resp
                else:
                    return {"status": 3, "message": "Incorrect Details"}, 401
            else:
                raise Exception("Unexpected error while fetching data")

    except Exception as e:
        app.logger.error(f"Error in login: {e}")
        return jsonify({"status": -1, "error": str(e)}), 500

@app.route('/api/signup', methods=['POST'])
def signup():
    try:
        data = request.json
        required_fields = ['username', 'password']
        if not all(data.get(field) for field in required_fields):
            return {"status": 2, "message": "Fields missing"}, 400

        if check_existing_user(data['username']):
            return {"status": 1, "message": "Username already exists"}, 409

        token = create_new_user(data)
        print(token)
        resp = make_response({"status": 0, "message": "Signup successful"})
        resp.set_cookie("session_token", token, httponly=False, secure=False)
        return resp

    except Exception as e:
        app.logger.error(f"Error in signup: {e}")
        return jsonify({"status": -1, "error": str(e)}), 500

@app.route('/api/logout', methods=['GET'])
def logout():
    resp = make_response({"status": 0})
    resp.delete_cookie("session_token")
    return resp




#Websocket Part

def get_user_sid(user_id):
    for sid, uid in user_connections.items():
        if str(uid)==user_id:
            return sid
    return None


# Handle Connect
@socketio.on('connect')
def handle_connect():
    user_id = authenticate(request)
    if user_id:
        user_connections[request.sid] = user_id  # Associate the session with the user ID
        print(f"User {user_id} connected with session token {request.cookies.get('session_token')}")
        emit('connected', {'message': 'Connection established','id':user_id},to=request.sid)  # Send a success message
    else:
        print("Unauthorized connection attempt.")
        emit('error', {'message': 'Unauthorized connection attempt','status':-1})


# Handle Disconnect
@socketio.on('disconnect')
def handle_disconnect():
   user_connections.pop(request.sid, None)

@socketio.on('get_all_users')
def handle_get_all_users():
    try:

        user_id = authenticate(request)  # Authenticate the client
        if not user_id:
            emit('error', {'status': -1, 'message': 'Unauthorized'}, to=request.sid)
            return

        try:
            conn, cursor = get_db_conn_cursor(True)
            # Fetch all user records
            cursor.execute("SELECT id as user_id, username FROM users")
            users = cursor.fetchall()  # Retrieve all rows

            # Convert the rows to a list of dictionaries
            users_list = [
                {
                    'user_id': user['user_id'],
                    'username': user['username'],

                }
                for user in users
            ]

            # Emit the response back to the client
            emit('all_users_response', {'status': 0, 'users': users_list}, to=request.sid)
        except Exception as e:
            app.logger.error(f"Error in get_all_users: {e}")
            emit('error', {'status': -5, 'message': str(e)}, to=request.sid)

    except Exception as e:
        app.logger.error(f"Error in get_all_users: {e}")
        emit('error', {'status': -5, 'message': str(e)}, to=request.sid)
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


#Send Message
@socketio.on('send_message')
def handle_send_message(data):
    try:
        sender_id = user_connections.get(request.sid)
        if not sender_id:
            emit('error', {'message': 'Unauthorized connection attempt', 'status': -1}, to=request.sid)
            return

        recipient_id = data.get('recipient_id')
        message_text = data.get('message')

        if not recipient_id or not message_text:
            emit('error', {'message': 'Missing recipient or message text', 'status': -2}, to=request.sid)
            return

        # if recipient_id == sender_id:
        #     return
        # Save the message to the database
        conversation_id = save_message(sender_id, recipient_id, message_text)

        # Emit the message to the recipient if they are connected

        recipient_sid = get_user_sid(recipient_id)

        if recipient_sid and not (str(sender_id)==recipient_id):
            emit('receive_message', {
                'sender_id': sender_id,
                'message': message_text,
                'conversation_id': conversation_id
            }, to=recipient_sid)

        # Emit confirmation to the sender
        emit('message_sent', {
            'recipient_id': recipient_id,
            'message': message_text,
            'conversation_id': conversation_id
        }, to=request.sid)

    except Exception as e:
        app.logger.error(f"Error in handle_send_message: {e}")
        emit('error', {'message': str(e),'status': -5}, to=request.sid)


@socketio.on('get_messages')
def handle_get_messages(data):
    # Authenticate the current user
    user_id = user_connections.get(request.sid)
    if not user_id:
        emit('error', {'message': 'Unauthorized', 'status': -1}, to=request.sid)
        return

    # Extract the target user ID from the data
    target_user_id = data.get('user_id')
    if not target_user_id:
        emit('error', {'message': 'Missing target user ID', 'status': -2}, to=request.sid)
        return

    # Fetch the conversation_id between the authenticated user and the target user
    try:
        conn, cursor = get_db_conn_cursor(True)
        cursor.execute('''
            SELECT id
            FROM conversations
            WHERE (user_1_id = %s AND user_2_id = %s)
               OR (user_1_id = %s AND user_2_id = %s)
        ''', (user_id, target_user_id, target_user_id, user_id))

        conversation = cursor.fetchone()

        if conversation:
            conversation_id = conversation["id"]

            # Fetch all messages between the users in the conversation
            cursor.execute('''
                SELECT m.id, m.sender_id, m.message, m.created_at, u.username
                FROM messages m
                JOIN users u ON m.sender_id = u.id
                WHERE m.conversation_id = %s
                ORDER BY m.created_at ASC
            ''', (conversation_id,))

            messages = cursor.fetchall()

            # Convert messages to a list of dictionaries
            messages_list = [
                {
                    'id': message['id'],
                    'sender_id': message['sender_id'],
                    'message': message['message'],
                    'created_at': message['created_at'],
                    'username': message['username']
                }
                for message in messages
            ]

            # Emit the messages to the client
            emit('messages', json.dumps({'status': 0, 'messages': messages_list},default=serialize_datetime), to=request.sid)
        else:
            emit('messages', json.dumps({'status': 0, 'messages': []}), to=request.sid)

    except Exception as e:
        app.logger.error(f"Error in get_messages: {e}")
        emit('error', {'message': str(e), 'status': -5}, to=request.sid)
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


#Load open conversations
@socketio.on('get_open_conversations')
def handle_get_open_conversations():
    sid = request.sid
    user_id = user_connections.get(sid)

    if not user_id:
        emit('error', {'message': 'Unauthorized access', 'status': -1}, to=sid)
        return

    try:
        # Fetch open conversations for the user
        result, status = get_open_conversations(sid)
        if status == 200:
            emit('open_conversations_response', json.dumps(result, default=serialize_datetime), to=sid)
        else:
            emit('error', {'message': 'Unable to fetch conversations', 'status': status}, to=sid)

    except Exception as e:
        app.logger.error(f"Error fetching open conversations: {e}")
        emit('error', {'message': 'Internal server error', 'status': -5}, to=sid)

def serialize_datetime(obj):
    """Serialize datetime objects to ISO format for JSON."""
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    raise TypeError("Type not serializable")







def get_open_conversations(sid):
    user_id = user_connections.get(sid)
    if not user_id:
        return {'status': -1, 'message': 'Unauthorized'}, 401
    try:
        conn, cursor = get_db_conn_cursor(True)
        cursor.execute('''
            SELECT 
                c.id AS conversation_id, 
                CASE 
                    WHEN c.user_1_id = %s THEN u2.id
                    ELSE u1.id
                END AS user_id,
                CASE 
                    WHEN c.user_1_id = %s THEN u2.username
                    ELSE u1.username
                END AS username,
                c.updated_at AS last_active
            FROM conversations c
            JOIN users u1 ON c.user_1_id = u1.id
            JOIN users u2 ON c.user_2_id = u2.id
            WHERE c.user_1_id = %s OR c.user_2_id = %s
            ORDER BY c.updated_at DESC
        ''', (user_id, user_id, user_id, user_id))

        conversations = cursor.fetchall()
        return {'status': 0, 'conversations': conversations}, 200
    except Exception as e:
        print(f"Error in get_open_conversations: {e}")
        return {'status': -1, 'message': 'Internal server error'}, 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def save_message(sender_id, recipient_id, message_text):
    try:
        conn, cursor = get_db_conn_cursor(True)
        cursor.execute('''
            SELECT id FROM conversations 
            WHERE (user_1_id = %s AND user_2_id = %s) 
               OR (user_1_id = %s AND user_2_id = %s)
        ''', (sender_id, recipient_id, recipient_id, sender_id))
        conversation = cursor.fetchone()

        if not conversation:
            cursor.execute('''
                INSERT INTO conversations (user_1_id, user_2_id) 
                VALUES (%s, %s)
            ''', (sender_id, recipient_id))
            conversation_id = cursor.lastrowid
        else:
            conversation_id = conversation["id"]

        cursor.execute('''
            INSERT INTO messages (conversation_id, sender_id, message)
            VALUES (%s, %s, %s)
        ''', (conversation_id, sender_id, message_text))
        return conversation_id
    except Exception as e:
        print(f"Error in saving message: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def get_id_pass(username):
    try:
        conn, cursor = get_db_conn_cursor(True)
        cursor.execute("SELECT id, password_hash FROM users WHERE username = %s", (username,))
        temp = cursor.fetchone()
        if temp:
            return temp["id"], temp["password_hash"]
        return None, None
    except Exception as e:
        print(f"Error in getting id and pass: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def check_existing_session(token):

    try:
        conn, cursor = get_db_conn_cursor(False)
        cursor.execute("SELECT EXISTS(SELECT 1 FROM sessions WHERE token = %s)", (token,))
        return cursor.fetchone()[0]
    except Exception as e:
        print(f"Error in checking existing session: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def generate_session_hash(user_id):
    try:
        conn, cursor = get_db_conn_cursor(False)
        session_token = secrets.token_hex(32)
        while check_existing_session(session_token):
            session_token = secrets.token_hex(32)
        cursor.execute("INSERT INTO sessions(id, token) VALUES(%s, %s)", (user_id, session_token))
        return session_token
    except Exception as e:
        print(f"Error in generating session hash: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def session_expired(token):
    try:
        conn, cursor = get_db_conn_cursor(False)
        cursor.execute(
            "SELECT EXISTS(SELECT 1 FROM sessions WHERE token = %s AND created_at > NOW() - INTERVAL 30 DAY)", (token,))
        return not cursor.fetchone()[0]
    except Exception as e:
        print(f"Error in checking expired session: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def authenticate(request):
    conn, cursor = get_db_conn_cursor(True)
    session_token = request.cookies.get('session_token')
    if session_token:
        if not session_expired(session_token):
            try:
                cursor.execute("SELECT id FROM sessions WHERE token = %s", (session_token,))
                user_id = cursor.fetchone()
                if user_id:
                    return user_id["id"]
            except Exception as e:
                print(f"Error in authentication: {e}")
                traceback.print_exc()
                return None
            finally:
                if cursor:
                    cursor.close()
                if conn:
                    conn.close()
    return None


def check_existing_user(username):

    try:
        conn,cursor=get_db_conn_cursor(False)
        cursor.execute("SELECT EXISTS(SELECT 1 FROM users WHERE username = %s)", (username,))
        return cursor.fetchone()[0]

    except Exception as e:
        print(f"Error in checking existing user: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def create_new_user(data):
    try:
        conn,cursor=get_db_conn_cursor(False)
        cursor.execute(
            """INSERT INTO users (username, password_hash) 
               VALUES (%s, %s)""",
            (data['username'], get_SHA512(data['password']))
        )
        user_id = cursor.lastrowid
        conn.commit()
        print(user_id)
        return generate_session_hash(user_id)
    except Exception as e:
        print(f"Error in create_new_user: {e}")
        traceback.print_exc()
        return None
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()



db_config = {
            "host": "localhost",
            "user": "root",
            "port": 3306,
            "password": "Aryan*123",
            "database": "chatdb"
        }

connection_pool=None

def get_db_conn_cursor(as_dict):
    try:
        if connection_pool:
            conn=connection_pool.get_connection()
            cursor=conn.cursor(dictionary=as_dict)
            return conn,cursor
        else:
            print("Error: Connection pool not initialized")
            return None
    except mysql.connector.Error as e:
        print(f"Error getting connection from pool: {e}")
        return None



def initialise_db():
    try:

        # Connect to MySQL Server (without specifying a database)
        conn = mysql.connector.connect(
            host="localhost",
            port=3306,
            user="root",
            password="Aryan*123"
        )

        cursor = conn.cursor()

        cursor.execute("CREATE DATABASE IF NOT EXISTS chatdb")
        cursor.close()
        conn.close()


        global connection_pool
        try:
            connection_pool = pooling.MySQLConnectionPool(
                pool_name="mypool",
                pool_size=32,
                autocommit=True,
                **db_config
            )
        except mysql.connector.Error as e:
            print(f"Error initializing connection pool: {e}")
            connection_pool = None

        try:
            conn,cursor=get_db_conn_cursor(False)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(255) NOT NULL UNIQUE,
                    password_hash CHAR(128) NOT NULL
                );
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS conversations (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_1_id INT NOT NULL,
                    user_2_id INT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    UNIQUE(user_1_id, user_2_id),
                    FOREIGN KEY (user_1_id) REFERENCES users(id),
                    FOREIGN KEY (user_2_id) REFERENCES users(id)
                );
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS messages (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    conversation_id INT NOT NULL,
                    sender_id INT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id),
                    FOREIGN KEY (sender_id) REFERENCES users(id)
                );
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sessions (
                    id INT NOT NULL,
                    token CHAR(64) NOT NULL UNIQUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (id) REFERENCES users(id)
                );
            ''')
        except Exception as e:
            print(f"Error in intialising db: {e}")
            traceback.print_exc()  # Print full traceback for debugging
            return None
        finally:
            if cursor:
                cursor.close()  # Always close cursor first
            if conn:
                conn.close()  # Close connection to return it to the pool

    except Exception as e:
        print(f"Error in intialising db: {e}")
        traceback.print_exc()


if __name__ == '__main__':
    # Initialize the database
    initialise_db()
    socketio.run(app,port=port, debug=True,allow_unsafe_werkzeug=True)