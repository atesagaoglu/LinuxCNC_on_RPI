import os
from flask import Flask, request, jsonify, send_from_directory
from flask_socketio import SocketIO


app = Flask(__name__, static_folder='.', static_url_path='')
app.config['SECRET_KEY'] = 'cnc_secret!'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

from real_linuxcnc import RealLinuxCNC
machine = RealLinuxCNC()
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'nc_files')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------------------------------------------------------------------------
# Telemetry Loop (WebSocket)
# ---------------------------------------------------------------------------
def telemetry_loop():
    """Background task that polls the machine state and broadcasts to clients."""
    while True:
        state = machine.get_state()
        socketio.emit('telemetry', state)
        
        logs = machine.get_logs()
        for log in logs:
            socketio.emit('log', log)
            
        socketio.sleep(0.1)  # 10Hz

socketio.start_background_task(telemetry_loop)

# ---------------------------------------------------------------------------
# Static Routes
# ---------------------------------------------------------------------------
@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

# ---------------------------------------------------------------------------
# REST API: File Management
# ---------------------------------------------------------------------------
@app.route('/api/files', methods=['GET'])
def list_files():
    files = []
    for filename in os.listdir(UPLOAD_FOLDER):
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.isfile(filepath):
            stat = os.stat(filepath)
            files.append({
                "name": filename,
                "size": stat.st_size,
                "date": stat.st_mtime
            })
    return jsonify(files)

@app.route('/api/files/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)
    machine.add_log('info', f"Uploaded file: {file.filename}")
    return jsonify({"success": True, "filename": file.filename})

@app.route('/api/files/<filename>', methods=['DELETE'])
def delete_file(filename):
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    if os.path.exists(filepath):
        os.remove(filepath)
        machine.add_log('warn', f"Deleted file: {filename}")
        return jsonify({"success": True})
    return jsonify({"error": "File not found"}), 404

# ---------------------------------------------------------------------------
# REST API: Machine Control
# ---------------------------------------------------------------------------
@app.route('/api/command', methods=['POST'])
def handle_command():
    data = request.json
    action = data.get('action')
    kwargs = data.get('kwargs', {})
    
    if not action:
        return jsonify({"error": "No action provided"}), 400
        
    machine.command(action, **kwargs)
    return jsonify({"success": True})

if __name__ == '__main__':
    print("Starting Flask server with Real LinuxCNC on http://0.0.0.0:5000")
    socketio.run(app, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)
