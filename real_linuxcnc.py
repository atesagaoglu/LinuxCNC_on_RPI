import threading
import time

try:
    import linuxcnc
except ImportError:
    print("Warning: 'linuxcnc' module not found. RealLinuxCNC will fail if used.")

class RealLinuxCNC:
    def __init__(self):
        self._connected = False
        self.s = None
        self.c = None
        self.e = None
        
        self.logs = []
        self._lock = threading.Lock()
        
        self._try_connect()
        
        # Start error polling thread
        self._running = True
        self._error_thread = threading.Thread(target=self._error_loop, daemon=True)
        self._error_thread.start()

    def _try_connect(self):
        """Try to connect to LinuxCNC NML buffers. Returns True if connected."""
        if self._connected:
            return True
            
        try:
            s = linuxcnc.stat()
            s.poll()  # Actually verify LinuxCNC is alive
            c = linuxcnc.command()
            e = linuxcnc.error_channel()
            self.s = s
            self.c = c
            self.e = e
            self._connected = True
            self._add_log_internal("info", "Connected to LinuxCNC engine")
            return True
        except Exception as ex:
            self._connected = False
            return False

    def _add_log_internal(self, level, message):
        """Add a log entry without acquiring the lock (caller must hold it or it's init time)."""
        self.logs.append({
            "timestamp": time.strftime("%H:%M:%S"),
            "level": level,
            "message": message
        })

    def _error_loop(self):
        """Continuously poll for LinuxCNC errors and add them to logs."""
        while self._running:
            if not self._connected:
                # Periodically try to reconnect
                with self._lock:
                    self._try_connect()
                time.sleep(2.0)
                continue
                
            try:
                error = self.e.poll()
                if error:
                    kind, text = error
                    with self._lock:
                        if kind in (linuxcnc.NML_ERROR, linuxcnc.OPERATOR_ERROR):
                            self._add_log_internal("error", text)
                        elif kind in (linuxcnc.NML_TEXT, linuxcnc.OPERATOR_TEXT):
                            self._add_log_internal("info", text)
                        elif kind in (linuxcnc.NML_DISPLAY, linuxcnc.OPERATOR_DISPLAY):
                            self._add_log_internal("info", text)
                else:
                    time.sleep(0.1)
            except Exception:
                self._connected = False
                time.sleep(1.0)

    def _get_status_string(self):
        """Map LinuxCNC task_state and interp_state to our simple status string."""
        if self.s.task_state == linuxcnc.STATE_ESTOP:
            return "E-STOP"
        elif self.s.task_state == linuxcnc.STATE_ESTOP_RESET:
            return "OFF"
        elif self.s.task_state == linuxcnc.STATE_ON:
            if self.s.interp_state == linuxcnc.INTERP_PAUSED:
                return "PAUSED"
            elif self.s.interp_state in (linuxcnc.INTERP_READING, linuxcnc.INTERP_WAITING):
                return "RUNNING"
            else:
                return "IDLE"
        return "UNKNOWN"

    def _ensure_mode(self, mode):
        self.s.poll()
        if self.s.task_mode != mode:
            self.c.mode(mode)
            self.c.wait_complete()

    def get_state(self):
        with self._lock:
            if not self._connected:
                return {
                    "status": "OFFLINE",
                    "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "homed": [False, False, False],
                    "spindle_rpm": 0,
                    "spindle_target": 0,
                    "feed_rate": 0,
                    "feed_target": 0,
                    "feed_override": 1.0,
                    "spindle_override": 1.0,
                    "progress": 0.0,
                    "active_file": None,
                    "active_line": 0
                }

            try:
                self.s.poll()
            except Exception as e:
                self._connected = False
                self._add_log_internal("error", f"Lost connection to LinuxCNC: {e}")
                return {
                    "status": "OFFLINE",
                    "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "homed": [False, False, False],
                    "spindle_rpm": 0,
                    "spindle_target": 0,
                    "feed_rate": 0,
                    "feed_target": 0,
                    "feed_override": 1.0,
                    "spindle_override": 1.0,
                    "progress": 0.0,
                    "active_file": None,
                    "active_line": 0
                }

            status = self._get_status_string()
            
            # Safe spindle access (varies by LinuxCNC version)
            spindle_rpm = 0
            spindle_override = 1.0
            if hasattr(self.s, 'spindle') and len(self.s.spindle) > 0:
                spindle = self.s.spindle[0]
                spindle_rpm = spindle.get('speed', 0)
                spindle_override = spindle.get('override', 1.0)
            
            # Calculate work coordinate position (what AXIS displays)
            # work_pos = actual_position - g5x_offset - g92_offset
            x, y, z = 0.0, 0.0, 0.0
            if hasattr(self.s, 'actual_position') and len(self.s.actual_position) >= 3:
                ax, ay, az = self.s.actual_position[0], self.s.actual_position[1], self.s.actual_position[2]
                
                ox, oy, oz = 0.0, 0.0, 0.0
                if hasattr(self.s, 'g5x_offset') and len(self.s.g5x_offset) >= 3:
                    ox, oy, oz = self.s.g5x_offset[0], self.s.g5x_offset[1], self.s.g5x_offset[2]
                
                gx, gy, gz = 0.0, 0.0, 0.0
                if hasattr(self.s, 'g92_offset') and len(self.s.g92_offset) >= 3:
                    gx, gy, gz = self.s.g92_offset[0], self.s.g92_offset[1], self.s.g92_offset[2]
                
                x = ax - ox - gx
                y = ay - oy - gy
                z = az - oz - gz
                
                # Debug: log position breakdown once after homing changes
                homed_now = tuple(bool(self.s.homed[i]) for i in range(3)) if hasattr(self.s, 'homed') and len(self.s.homed) >= 3 else (False, False, False)
                if not hasattr(self, '_last_homed') or self._last_homed != homed_now:
                    self._last_homed = homed_now
                    self._add_log_internal("info", f"POS DEBUG: actual=({ax:.4f},{ay:.4f},{az:.4f}) g5x=({ox:.4f},{oy:.4f},{oz:.4f}) g92=({gx:.4f},{gy:.4f},{gz:.4f}) => work=({x:.4f},{y:.4f},{z:.4f}) homed={homed_now}")

            # Check homing status
            homed = [False, False, False]
            if hasattr(self.s, 'homed') and len(self.s.homed) >= 3:
                homed = [bool(self.s.homed[i]) for i in range(3)]

            state = {
                "status": status,
                "position": {"x": x, "y": y, "z": z},
                "homed": homed,
                "spindle_rpm": spindle_rpm,
                "spindle_target": spindle_rpm,
                "feed_rate": getattr(self.s, 'current_vel', 0) * 60,
                "feed_target": 0,
                "feed_override": getattr(self.s, 'feedrate', 1.0),
                "spindle_override": spindle_override,
                "progress": 0.0,
                "active_file": getattr(self.s, 'file', None),
                "active_line": getattr(self.s, 'motion_line', 0),
            }
            
            if state["active_file"]:
                state["active_file"] = state["active_file"].split('/')[-1]
                
            return state

    def get_logs(self):
        with self._lock:
            logs = self.logs.copy()
            self.logs = []
            return logs

    def add_log(self, level, message):
        with self._lock:
            self._add_log_internal(level, message)

    def command(self, action, **kwargs):
        """Execute a command via linuxcnc.command()"""
        with self._lock:
            if not self._connected:
                self._add_log_internal("error", f"Cannot execute '{action}': LinuxCNC is OFFLINE")
                return
                
            try:
                self.s.poll()
                current_task_state = self.s.task_state
                current_task_mode = self.s.task_mode
                current_interp = self.s.interp_state
                
                self._add_log_internal("info", 
                    f"CMD '{action}' | task_state={current_task_state} task_mode={current_task_mode} interp={current_interp}")

                if action == "toggle_estop":
                    if current_task_state == linuxcnc.STATE_ESTOP:
                        self._add_log_internal("info", f"Sending STATE_ESTOP_RESET (val={linuxcnc.STATE_ESTOP_RESET})")
                        self.c.state(linuxcnc.STATE_ESTOP_RESET)
                        self.c.wait_complete()
                        self.s.poll()
                        self._add_log_internal("info", f"After reset: task_state={self.s.task_state}")
                    else:
                        self._add_log_internal("info", f"Sending STATE_ESTOP (val={linuxcnc.STATE_ESTOP})")
                        self.c.state(linuxcnc.STATE_ESTOP)
                        self.s.poll()
                        self._add_log_internal("error", "EMERGENCY STOP ACTIVATED")

                elif action == "power_on":
                    if current_task_state == linuxcnc.STATE_ESTOP:
                        self._add_log_internal("error", "Cannot power on: Release E-Stop first.")
                        return
                    self._add_log_internal("info", f"Sending STATE_ON (val={linuxcnc.STATE_ON})")
                    self.c.state(linuxcnc.STATE_ON)
                    self.c.wait_complete()
                    self.s.poll()
                    self._add_log_internal("info", f"After power on: task_state={self.s.task_state}")

                elif action == "start":
                    self._ensure_mode(linuxcnc.MODE_AUTO)
                    self.c.auto(linuxcnc.AUTO_RUN, 0)
                    self._add_log_internal("info", "Program started")

                elif action == "pause":
                    self.c.auto(linuxcnc.AUTO_PAUSE)
                    self._add_log_internal("info", "Program paused")

                elif action == "stop":
                    self.c.abort()
                    self._add_log_internal("warn", "Program aborted")



                elif action in ("home_x", "home_y", "home_z"):
                    self._ensure_mode(linuxcnc.MODE_MANUAL)
                    self.c.teleop_enable(0)  # Must be in joint mode to home
                    joint_map = {"home_x": 0, "home_y": 1, "home_z": 2}
                    joint = joint_map[action]
                    axis_name = action[-1].upper()
                    self._add_log_internal("info", f"Homing joint {joint} ({axis_name}) (joint mode)")
                    self.c.home(joint)
                    self._add_log_internal("info", f"Home {axis_name} commanded")

                elif action == "jog":
                    self._ensure_mode(linuxcnc.MODE_MANUAL)
                    axis_map = {"x": 0, "y": 1, "z": 2}
                    axis_str = kwargs.get("axis", "x")
                    axis_idx = axis_map.get(axis_str, 0)
                    distance = kwargs.get("distance", 0)
                    velocity = kwargs.get("velocity", 60)
                    
                    speed = velocity / 60.0  # convert mm/min to mm/sec
                    # Direction is carried by the sign of the speed
                    if distance < 0:
                        speed = -speed
                    
                    self._add_log_internal("info", f"Jog: axis={axis_str} idx={axis_idx} dist={distance} speed={speed}")
                    
                    try:
                        self.c.teleop_enable(1)
                        self.c.jog(linuxcnc.JOG_INCREMENT, False, axis_idx, speed, abs(distance))
                    except Exception as e1:
                        self._add_log_internal("warn", f"Teleop jog failed ({e1}), trying joint mode")
                        try:
                            self.c.teleop_enable(0)
                            self.c.jog(linuxcnc.JOG_INCREMENT, True, axis_idx, speed, abs(distance))
                        except Exception as e2:
                            self._add_log_internal("error", f"Joint jog also failed: {e2}")

                elif action == "override_feed":
                    val = kwargs.get("value", 1.0)
                    self.c.feedrate(val)

                elif action == "override_spindle":
                    val = kwargs.get("value", 1.0)
                    self.c.spindleoverride(val)

                elif action == "load_file":
                    filename = kwargs.get("filename")
                    import os
                    filepath = os.path.join(os.path.dirname(__file__), 'nc_files', filename)
                    if os.path.exists(filepath):
                        self._ensure_mode(linuxcnc.MODE_AUTO)
                        self.c.program_open(filepath)
                        self._add_log_internal("info", f"Loaded file: {filename}")
                    else:
                        self._add_log_internal("error", f"File not found: {filename}")

                else:
                    self._add_log_internal("warn", f"Unknown command: {action}")

            except Exception as e:
                self._add_log_internal("error", f"Command '{action}' failed: {e}")
