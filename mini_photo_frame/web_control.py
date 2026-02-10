"""
Web control server for the photo frame application.
Provides REST API and web interface for remote control.
"""
import threading
import time
from flask import Flask, jsonify, request, render_template_string
from flask_cors import CORS
import logging

logger = logging.getLogger(__name__)

# HTML template for the web interface
WEB_UI_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Photo Frame Control</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body {
            font-family: Arial, sans-serif;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background: #f5f5f5;
        }
        .card {
            background: white;
            border-radius: 8px;
            padding: 20px;
            margin: 20px 0;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        h1, h2 {
            color: #333;
        }
        button {
            background: #4CAF50;
            color: white;
            border: none;
            padding: 10px 20px;
            margin: 5px;
            border-radius: 4px;
            cursor: pointer;
            font-size: 14px;
        }
        button:hover {
            background: #45a049;
        }
        button.danger {
            background: #f44336;
        }
        button.danger:hover {
            background: #da190b;
        }
        button.secondary {
            background: #2196F3;
        }
        button.secondary:hover {
            background: #0b7dda;
        }
        input, select {
            padding: 8px;
            margin: 5px;
            border: 1px solid #ddd;
            border-radius: 4px;
            font-size: 14px;
        }
        .status {
            padding: 10px;
            background: #e7f3ff;
            border-left: 4px solid #2196F3;
            margin: 10px 0;
        }
        .error {
            background: #ffebee;
            border-left-color: #f44336;
        }
        .success {
            background: #e8f5e9;
            border-left-color: #4CAF50;
        }
        .queue-item {
            padding: 8px;
            margin: 4px 0;
            background: #f9f9f9;
            border-left: 3px solid #2196F3;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .queue-controls {
            display: flex;
            gap: 5px;
        }
        .queue-controls button {
            padding: 5px 10px;
            font-size: 12px;
        }
    </style>
</head>
<body>
    <h1>📸 Photo Frame Control</h1>
    
    <div class="card">
        <h2>Current Status</h2>
        <div id="status" class="status">Loading...</div>
        <button onclick="updateStatus()">Refresh Status</button>
    </div>
    
    <div class="card">
        <h2>Photo Controls</h2>
        <button onclick="triggerAction('next')">Next Photo</button>
        <button onclick="triggerAction('back')">Previous Photo</button>
        <button onclick="triggerAction('reshuffle')">Reshuffle</button>
        <button onclick="triggerAction('sync')">Sync Now</button>
        <button onclick="triggerAction('sleep')" class="secondary">Sleep</button>
        <button onclick="triggerAction('unsleep')" class="secondary">Unsleep</button>
        <button onclick="triggerAction('exit')" class="danger">Exit Application</button>
    </div>
    
    <div class="card">
        <h2>Settings</h2>
        <label>Display Interval (minutes):</label>
        <input type="number" id="display_interval" min="1" max="1440" value="45">
        <button onclick="updateSetting('display_interval')">Update</button>
        <br><br>
        
        <label>Sync Interval (minutes):</label>
        <input type="number" id="sync_interval" min="1" max="1440" value="1440">
        <button onclick="updateSetting('sync_interval')">Update</button>
        <br><br>
        
        <label>Shuffle Mode:</label>
        <select id="shuffle">
            <option value="true">Enabled</option>
            <option value="false">Disabled</option>
        </select>
        <button onclick="updateSetting('shuffle')">Update</button>
        <br><br>
        
        <label>Display Mode:</label>
        <select id="display_mode">
            <option value="simple">Simple</option>
            <option value="original">Original</option>
        </select>
        <button onclick="updateSetting('display_mode')">Update</button>
        <br><br>
        
        <label>Show Captions:</label>
        <select id="show_captions">
            <option value="true">Yes</option>
            <option value="false">No</option>
        </select>
        <button onclick="updateSetting('show_captions')">Update</button>
        <br><br>
        
        <label>Rotation (degrees):</label>
        <select id="rotation">
            <option value="0">0°</option>
            <option value="90">90°</option>
            <option value="180">180°</option>
            <option value="270">270°</option>
        </select>
        <button onclick="updateSetting('rotation')">Update</button>
        <br><br>
        
        <label>Sleep Mode:</label>
        <select id="sleep_enabled">
            <option value="false">Disabled</option>
            <option value="true">Enabled</option>
        </select>
        <button onclick="updateSetting('sleep_enabled')">Update</button>
        <br><br>
        
        <label>Sleep Start Time (HH:MM):</label>
        <input type="text" id="sleep_start_time" pattern="[0-9]{2}:[0-9]{2}" placeholder="23:00" value="23:00">
        <button onclick="updateSetting('sleep_start_time')">Update</button>
        <br><br>
        
        <label>Sleep End Time (HH:MM):</label>
        <input type="text" id="sleep_end_time" pattern="[0-9]{2}:[0-9]{2}" placeholder="06:00" value="06:00">
        <button onclick="updateSetting('sleep_end_time')">Update</button>
        <br><br>
        
        <label>Config Sync Mode:</label>
        <select id="config_sync_mode">
            <option value="immediate">Immediate</option>
            <option value="on_sync">On Sync</option>
        </select>
        <button onclick="updateSetting('config_sync_mode')">Update</button>
    </div>
    
    <div class="card">
        <h2>Photo Queue</h2>
        <input type="text" id="queue_search" placeholder="Search queue..." onkeyup="searchQueue()">
        <button onclick="searchQueue()">Search</button>
        <button onclick="updateQueue()">Refresh Queue</button>
        <div id="queue_list"></div>
    </div>
    
    <script>
        function updateStatus() {
            fetch('/api/status')
                .then(r => r.json())
                .then(data => {
                    const statusDiv = document.getElementById('status');
                    statusDiv.className = 'status success';
                    statusDiv.innerHTML = `
                        <strong>Current Photo:</strong> ${data.current_photo || 'N/A'}<br>
                        <strong>Photo Index:</strong> ${data.current_index} / ${data.total_photos}<br>
                        <strong>Display Interval:</strong> ${data.display_interval / 60} minutes<br>
                        <strong>Sync Interval:</strong> ${data.sync_interval / 60} minutes<br>
                        <strong>Shuffle:</strong> ${data.shuffle ? 'Enabled' : 'Disabled'}<br>
                        <strong>Display Mode:</strong> ${data.display_mode}<br>
                        <strong>Show Captions:</strong> ${data.show_captions ? 'Yes' : 'No'}<br>
                        <strong>Rotation:</strong> ${data.rotation}°<br>
                        <strong>Sleep Mode:</strong> ${data.sleep_enabled ? 'Enabled' : 'Disabled'}<br>
                        <strong>Online:</strong> ${data.is_online ? 'Yes' : 'No'}<br>
                        <strong>Last Sync:</strong> ${data.last_sync_time || 'Never'}
                    `;
                    
                    // Update form values
                    document.getElementById('display_interval').value = data.display_interval / 60;
                    document.getElementById('sync_interval').value = data.sync_interval / 60;
                    document.getElementById('shuffle').value = data.shuffle.toString();
                    document.getElementById('display_mode').value = data.display_mode;
                    document.getElementById('show_captions').value = data.show_captions.toString();
                    document.getElementById('rotation').value = data.rotation.toString();
                    document.getElementById('sleep_enabled').value = data.sleep_enabled.toString();
                    document.getElementById('sleep_start_time').value = data.sleep_start_time || '23:00';
                    document.getElementById('sleep_end_time').value = data.sleep_end_time || '06:00';
                    document.getElementById('config_sync_mode').value = data.config_sync_mode || 'immediate';
                })
                .catch(err => {
                    document.getElementById('status').className = 'status error';
                    document.getElementById('status').innerHTML = 'Error: ' + err;
                });
        }
        
        function triggerAction(action) {
            fetch('/api/action', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({action: action})
            })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    updateStatus();
                } else {
                    alert('Error: ' + data.message);
                }
            })
            .catch(err => alert('Error: ' + err));
        }
        
        function updateSetting(setting) {
            let value;
            if (setting === 'display_interval' || setting === 'sync_interval') {
                value = parseInt(document.getElementById(setting).value) * 60; // Convert to seconds
            } else if (setting === 'shuffle' || setting === 'show_captions' || setting === 'sleep_enabled') {
                value = document.getElementById(setting).value === 'true';
            } else if (setting === 'rotation') {
                value = parseInt(document.getElementById(setting).value);
            } else {
                value = document.getElementById(setting).value;
            }
            
            fetch('/api/settings', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({setting: setting, value: value})
            })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    updateStatus();
                } else {
                    alert('Error: ' + data.message);
                }
            })
            .catch(err => alert('Error: ' + err));
        }
        
        function updateQueue() {
            fetch('/api/queue')
                .then(r => r.json())
                .then(data => {
                    const queueDiv = document.getElementById('queue_list');
                    queueDiv.innerHTML = '';
                    data.queue.forEach((photo, index) => {
                        const item = document.createElement('div');
                        item.className = 'queue-item';
                        item.innerHTML = `
                            <span>${index + 1}. ${photo}</span>
                            <div class="queue-controls">
                                <button onclick="movePhoto(${index}, 'up')">↑</button>
                                <button onclick="movePhoto(${index}, 'down')">↓</button>
                                <button onclick="movePhoto(${index}, 'top')">Top</button>
                            </div>
                        `;
                        queueDiv.appendChild(item);
                    });
                })
                .catch(err => {
                    document.getElementById('queue_list').innerHTML = '<div class="error">Error loading queue</div>';
                });
        }
        
        function movePhoto(index, direction) {
            let endpoint = '/api/queue/move_up';
            if (direction === 'down') endpoint = '/api/queue/move_down';
            else if (direction === 'top') endpoint = '/api/queue/move_to_top';
            
            fetch(endpoint, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({photo_index: index})
            })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    updateQueue();
                    updateStatus();
                } else {
                    alert('Error: ' + data.message);
                }
            })
            .catch(err => alert('Error: ' + err));
        }
        
        function searchQueue() {
            const query = document.getElementById('queue_search').value;
            if (!query) {
                updateQueue();
                return;
            }
            
            fetch(`/api/queue/search?q=${encodeURIComponent(query)}`)
                .then(r => r.json())
                .then(data => {
                    const queueDiv = document.getElementById('queue_list');
                    queueDiv.innerHTML = '';
                    if (data.results.length === 0) {
                        queueDiv.innerHTML = '<div>No matches found</div>';
                        return;
                    }
                    data.results.forEach((photo, idx) => {
                        const item = document.createElement('div');
                        item.className = 'queue-item';
                        item.innerHTML = `
                            <span>${photo}</span>
                            <div class="queue-controls">
                                <button onclick="movePhoto(${data.original_indices[idx]}, 'up')">↑</button>
                                <button onclick="movePhoto(${data.original_indices[idx]}, 'down')">↓</button>
                                <button onclick="movePhoto(${data.original_indices[idx]}, 'top')">Top</button>
                            </div>
                        `;
                        queueDiv.appendChild(item);
                    });
                })
                .catch(err => {
                    document.getElementById('queue_list').innerHTML = '<div class="error">Error searching queue</div>';
                });
        }
        
        // Auto-refresh status every 5 seconds
        setInterval(updateStatus, 5000);
        updateStatus();
        updateQueue();
    </script>
</body>
</html>
"""


class PhotoFrameState:
    """Thread-safe state manager for photo frame application"""
    
    def __init__(self):
        self._lock = threading.Lock()
        self._action_queue = []  # Queue of actions to execute
        self._settings = {}
        self._status = {
            'current_photo': None,
            'current_index': 0,
            'total_photos': 0,
            'is_online': True,
            'last_sync_time': None
        }
        self._pending_config_changes = {}
        self._sleep_override = False
        self._unsleep_override = False
        self._queue_reference = None  # Reference to photos_to_display list
        self._current_index = 0  # Current position in the queue
    
    def queue_action(self, action):
        """Queue an action to be executed by the main loop"""
        with self._lock:
            self._action_queue.append(action)
            logger.info(f"Queued action: {action}")
    
    def get_action(self):
        """Get and remove the next action from the queue"""
        with self._lock:
            if self._action_queue:
                return self._action_queue.pop(0)
            return None
    
    def update_setting(self, key, value):
        """Update a setting value"""
        with self._lock:
            old_value = self._settings.get(key)
            self._settings[key] = value
            logger.info(f"Updated setting {key}: {old_value} -> {value}")
            return True
    
    def get_setting(self, key, default=None):
        """Get a setting value"""
        with self._lock:
            return self._settings.get(key, default)
    
    def get_all_settings(self):
        """Get all settings"""
        with self._lock:
            return self._settings.copy()
    
    def update_status(self, **kwargs):
        """Update status information"""
        with self._lock:
            self._status.update(kwargs)
    
    def get_status(self):
        """Get current status"""
        with self._lock:
            status = self._status.copy()
            status['settings'] = self._settings.copy()
            return status
    
    def initialize_settings(self, settings):
        """Initialize settings from the main application"""
        with self._lock:
            self._settings.update(settings)
    
    def get_pending_config_changes(self):
        """Get pending config changes"""
        with self._lock:
            return self._pending_config_changes.copy()
    
    def clear_pending_config_changes(self):
        """Clear pending config changes"""
        with self._lock:
            self._pending_config_changes.clear()
    
    def add_pending_config_change(self, key, value):
        """Add a pending config change"""
        with self._lock:
            self._pending_config_changes[key] = value
    
    def set_queue_reference(self, queue_list):
        """Set reference to the photo queue list for manipulation"""
        with self._lock:
            self._queue_reference = queue_list
    
    def set_current_index(self, index):
        """Set the current index in the queue"""
        with self._lock:
            self._current_index = index
    
    def move_photo_in_queue(self, index, direction):
        """Move a photo in the queue (up, down, or to top)"""
        with self._lock:
            if not self._queue_reference or index < 0 or index >= len(self._queue_reference):
                return False
            
            if direction == 'up' and index > 0:
                self._queue_reference[index], self._queue_reference[index - 1] = \
                    self._queue_reference[index - 1], self._queue_reference[index]
                return True
            elif direction == 'down' and index < len(self._queue_reference) - 1:
                self._queue_reference[index], self._queue_reference[index + 1] = \
                    self._queue_reference[index + 1], self._queue_reference[index]
                return True
            elif direction == 'top' and index > 0:
                photo = self._queue_reference.pop(index)
                self._queue_reference.insert(0, photo)
                return True
            return False
    
    def search_queue(self, query):
        """Search the queue for photos matching query"""
        with self._lock:
            if not self._queue_reference:
                return [], []
            
            query_lower = query.lower()
            results = []
            indices = []
            
            for i, photo in enumerate(self._queue_reference):
                if query_lower in photo.lower():
                    results.append(photo)
                    indices.append(i)
            
            return results, indices


class WebControlServer:
    """Web server for controlling the photo frame"""
    
    def __init__(self, state, port=5000, host='0.0.0.0'):
        self.state = state
        self.port = port
        self.host = host
        self.app = Flask(__name__)
        CORS(self.app)  # Enable CORS for API access
        self._setup_routes()
        self._thread = None
        self._running = False
    
    def _setup_routes(self):
        """Set up Flask routes"""
        
        @self.app.route('/')
        def index():
            """Serve the web UI"""
            return render_template_string(WEB_UI_TEMPLATE)
        
        @self.app.route('/api/status', methods=['GET'])
        def get_status():
            """Get current status"""
            status = self.state.get_status()
            settings = self.state.get_all_settings()
            
            # Merge settings into status for convenience
            response = {
                'current_photo': status.get('current_photo'),
                'current_index': status.get('current_index', 0),
                'total_photos': status.get('total_photos', 0),
                'is_online': status.get('is_online', True),
                'last_sync_time': status.get('last_sync_time'),
                'display_interval': settings.get('display_interval', 2700),
                'sync_interval': settings.get('sync_interval', 86400),
                'shuffle': settings.get('shuffle', True),
                'display_mode': settings.get('display_mode', 'simple'),
                'rotation': settings.get('rotation', 0),
                'show_captions': settings.get('show_captions', True),
                'sleep_enabled': settings.get('sleep_enabled', False),
                'sleep_start_time': settings.get('sleep_start_time', '23:00'),
                'sleep_end_time': settings.get('sleep_end_time', '06:00'),
                'config_sync_mode': settings.get('config_sync_mode', 'immediate')
            }
            return jsonify(response)
        
        @self.app.route('/api/action', methods=['POST'])
        def trigger_action():
            """Trigger an action (next, back, reshuffle, sync, exit, sleep, unsleep)"""
            data = request.get_json()
            action = data.get('action')
            
            if action not in ['next', 'back', 'reshuffle', 'sync', 'exit', 'sleep', 'unsleep']:
                return jsonify({'success': False, 'message': 'Invalid action'}), 400
            
            self.state.queue_action(action)
            return jsonify({'success': True, 'message': f'Action {action} queued'})
        
        @self.app.route('/api/settings', methods=['POST'])
        def update_setting():
            """Update a setting"""
            data = request.get_json()
            setting = data.get('setting')
            value = data.get('value')
            
            if setting is None or value is None:
                return jsonify({'success': False, 'message': 'Missing setting or value'}), 400
            
            # Validate setting names
            valid_settings = ['display_interval', 'sync_interval', 'shuffle', 
                            'display_mode', 'rotation', 'show_captions', 'sleep_enabled',
                            'sleep_start_time', 'sleep_end_time', 'config_sync_mode']
            if setting not in valid_settings:
                return jsonify({'success': False, 'message': 'Invalid setting name'}), 400
            
            # Type conversion
            if setting in ['display_interval', 'sync_interval', 'rotation']:
                try:
                    value = int(value)
                except ValueError:
                    return jsonify({'success': False, 'message': 'Invalid numeric value'}), 400
            
            if setting in ['shuffle', 'show_captions', 'sleep_enabled']:
                value = value if isinstance(value, bool) else str(value).lower() == 'true'
            
            self.state.update_setting(setting, value)
            return jsonify({'success': True, 'message': f'Setting {setting} updated'})
        
        @self.app.route('/api/settings', methods=['GET'])
        def get_settings():
            """Get all settings"""
            return jsonify(self.state.get_all_settings())
        
        @self.app.route('/api/queue', methods=['GET'])
        def get_queue():
            """Get current photo queue order, starting from current photo"""
            queue_ref = self.state._queue_reference
            if queue_ref is None:
                return jsonify({'queue': []})
            
            with self.state._lock:
                if not queue_ref:
                    return jsonify({'queue': []})
                
                # Get current index from status
                current_idx = self.state._current_index
                
                # Return queue starting from current photo (current photo at top)
                # This shows progress through the queue
                queue = list(queue_ref[current_idx:]) if current_idx < len(queue_ref) else []
            
            return jsonify({'queue': queue})
        
        @self.app.route('/api/queue/move_up', methods=['POST'])
        def move_up():
            """Move photo up in queue"""
            data = request.get_json()
            index = data.get('photo_index')
            if index is None:
                return jsonify({'success': False, 'message': 'Missing photo_index'}), 400
            
            # Convert relative index (from displayed queue) to absolute index
            with self.state._lock:
                current_idx = self.state._current_index
                absolute_index = current_idx + index
            
            success = self.state.move_photo_in_queue(absolute_index, 'up')
            return jsonify({'success': success, 'message': 'Moved up' if success else 'Cannot move up'})
        
        @self.app.route('/api/queue/move_down', methods=['POST'])
        def move_down():
            """Move photo down in queue"""
            data = request.get_json()
            index = data.get('photo_index')
            if index is None:
                return jsonify({'success': False, 'message': 'Missing photo_index'}), 400
            
            # Convert relative index (from displayed queue) to absolute index
            with self.state._lock:
                current_idx = self.state._current_index
                absolute_index = current_idx + index
            
            success = self.state.move_photo_in_queue(absolute_index, 'down')
            return jsonify({'success': success, 'message': 'Moved down' if success else 'Cannot move down'})
        
        @self.app.route('/api/queue/move_to_top', methods=['POST'])
        def move_to_top():
            """Move photo to top of queue (current position)"""
            data = request.get_json()
            index = data.get('photo_index')
            if index is None:
                return jsonify({'success': False, 'message': 'Missing photo_index'}), 400
            
            # Convert relative index (from displayed queue) to absolute index
            # Move to "top" means move to current position (index 0 in displayed queue = current_index in absolute)
            with self.state._lock:
                current_idx = self.state._current_index
                absolute_index = current_idx + index
            
            # Move to current position (which is the "top" of the displayed queue)
            success = self.state.move_photo_in_queue(absolute_index, 'top')
            return jsonify({'success': success, 'message': 'Moved to top' if success else 'Cannot move to top'})
        
        @self.app.route('/api/queue/search', methods=['GET'])
        def search_queue():
            """Search queue for photos matching query"""
            query = request.args.get('q', '')
            if not query:
                return jsonify({'results': [], 'original_indices': []})
            
            results, absolute_indices = self.state.search_queue(query)
            
            # Convert absolute indices to relative indices (for display)
            with self.state._lock:
                current_idx = self.state._current_index
                relative_indices = [idx - current_idx for idx in absolute_indices if idx >= current_idx]
                # Filter results to only show those from current position onwards
                filtered_results = [results[i] for i, abs_idx in enumerate(absolute_indices) if abs_idx >= current_idx]
            
            return jsonify({'results': filtered_results, 'original_indices': relative_indices})
    
    def start(self):
        """Start the web server in a separate thread"""
        if self._running:
            logger.warning("Web server is already running")
            return
        
        def run_server():
            self._running = True
            logger.info(f"Starting web control server on http://{self.host}:{self.port}")
            try:
                self.app.run(host=self.host, port=self.port, debug=False, use_reloader=False)
            except Exception as e:
                logger.error(f"Web server error: {e}")
                self._running = False
        
        self._thread = threading.Thread(target=run_server, daemon=True)
        self._thread.start()
        
        # Give it a moment to start
        time.sleep(0.5)
        if self._running:
            logger.info(f"Web control server started successfully on http://{self.host}:{self.port}")
    
    def stop(self):
        """Stop the web server"""
        self._running = False
        # Flask doesn't have a clean shutdown, but since it's a daemon thread,
        # it will be terminated when the main process exits
