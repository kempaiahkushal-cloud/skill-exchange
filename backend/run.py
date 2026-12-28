import os
from flask_migrate import upgrade
from app import create_app
from app.extensions import socketio

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        upgrade()  # apply migrations in backend/migrations (creates/updates tables)
    socketio.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 5001)), debug=True, allow_unsafe_werkzeug=True)
