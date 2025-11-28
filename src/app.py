"""
Halcyon Flight Computer - Web-Based Sensor Dashboard
Real-time BMP280 + MPU6050 sensor monitoring with Flask and WebSocket.

This app serves a web dashboard that displays live sensor data
(temperature, pressure, altitude, accel, gyro) from a Heltec ESP32
connected via serial port.
"""

import os
import time
import threading
from collections import deque

from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO, emit
import serial as pyserial  # Renamed to avoid conflicts with 'serial' variables
import sys

# Debug output to verify pyserial is correctly loaded
print("=== DASHBOARD START ===")
print("Python exe:", sys.executable)
print("serial module file:", getattr(pyserial, "__file__", None))
print("Has Serial:", hasattr(pyserial, "Serial"))

print("DEBUG Using pyserial from:", getattr(pyserial, "__file__", None))
print("DEBUG Has Serial:", hasattr(pyserial, "Serial"))


# Flask / Socket.IO setup
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Initialize Flask app with templates directory
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))
app.config["SECRET_KEY"] = "halcyon-flight-computer"
app.config["TEMPLATES_AUTO_RELOAD"] = True  # Auto-reload templates during development
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0  # Disable caching for static files

# Initialize Socket.IO for real-time bidirectional communication
socketio = SocketIO(app, cors_allowed_origins="*")


@app.after_request
def disable_cache(response):
    """Force browsers to always fetch fresh data instead of using cached versions."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# Historical sensor data stored in circular buffers (last 300 readings)
# Deques automatically discard oldest values when maxlen is reached
data_buffer = {
    "temperature": deque(maxlen=300),
    "pressure": deque(maxlen=300),
    "altitude": deque(maxlen=300),
    "accel_x": deque(maxlen=300),
    "accel_y": deque(maxlen=300),
    "accel_z": deque(maxlen=300),
    "gyro_x": deque(maxlen=300),
    "gyro_y": deque(maxlen=300),
    "gyro_z": deque(maxlen=300),
    "timestamps": deque(maxlen=300),
}

# Current (most recent) sensor readings sent to the frontend
current_readings = {
    "temperature": 0.0,
    "pressure": 0.0,
    "altitude": 0.0,
    "accel_x": 0.0,
    "accel_y": 0.0,
    "accel_z": 0.0,
    "gyro_x": 0.0,
    "gyro_y": 0.0,
    "gyro_z": 0.0,
    "status": "Disconnected",
}

# Serial connection state variables
serial_port = None  # pyserial.Serial object for COM port communication
reading_thread = None  # Background thread that reads from serial port
is_running = False  # Flag to control the reading thread loop
device_connected = False  # Tracks whether ESP32 is successfully connected


def parse_sensor_data(line: str):
    """
    Parse a single line from the serial port and extract sensor values.

    Expected format from firmware:
    - BMP280:
        "Temp: XX.XX °C"
        "Pressure: XXX.XX hPa"
        "Altitude: XXXX.XX m"
    - MPU6050:
        "Accel X: XX.XX m/s^2, Y: XX.XX m/s^2, Z: XX.XX m/s^2"
        "Gyro X: XX.XX rad/s, Y: XX.XX rad/s, Z: XX.XX rad/s"
    
    Returns:
        tuple: (sensor_type(s), value(s)) or (None, None) if parsing fails
               For multi-axis sensors, returns tuple of types and tuple of values
    """
    try:
        # BMP280 Temperature
        if "Temp:" in line:
            value = float(line.split(":")[1].split("°")[0].strip())
            return "temperature", value

        # BMP280 Pressure
        if "Pressure:" in line:
            value = float(line.split(":")[1].split("hPa")[0].strip())
            return "pressure", value

        # BMP280 Altitude
        if "Altitude:" in line:
            value = float(line.split(":")[1].split("m")[0].strip())
            return "altitude", value

        # MPU6050 Acceleration (all 3 axes in one line)
        if "Accel X:" in line:
            parts = line.split(",")
            accel_x = float(parts[0].split(":")[1].strip().split()[0])
            accel_y = float(parts[1].split(":")[1].strip().split()[0])
            accel_z = float(parts[2].split(":")[1].strip().split()[0])
            return ("accel_x", "accel_y", "accel_z"), (accel_x, accel_y, accel_z)

        # MPU6050 Gyroscope (all 3 axes in one line)
        if "Gyro X:" in line:
            parts = line.split(",")
            gyro_x = float(parts[0].split(":")[1].strip().split()[0])
            gyro_y = float(parts[1].split(":")[1].strip().split()[0])
            gyro_z = float(parts[2].split(":")[1].strip().split()[0])
            return ("gyro_x", "gyro_y", "gyro_z"), (gyro_x, gyro_y, gyro_z)

    except Exception as e:
        print(f"[PARSE] Failed to parse line '{line}': {e}")

    # Return None if line doesn't match any expected format
    return None, None


def read_serial():
    """
    Background thread to continuously read from the serial port.
    
    This function runs in a separate thread and:
    1. Reads lines from the serial port (ESP32)
    2. Parses sensor data from each line
    3. Accumulates a complete reading cycle (all 9 sensor values)
    4. Emits complete data sets to connected web clients via WebSocket
    5. Handles errors gracefully and stops after too many consecutive failures
    """
    global serial_port, is_running, current_readings

    # Accumulator for a complete reading cycle (all sensors)
    # Waits until all values are received before emitting to frontend
    reading_cycle = {
        "temperature": None,
        "pressure": None,
        "altitude": None,
        "accel_x": None,
        "accel_y": None,
        "accel_z": None,
        "gyro_x": None,
        "gyro_y": None,
        "gyro_z": None,
    }

    # Rate limiting: only emit complete readings every 0.1 seconds (10 Hz)
    last_emit_time = time.time()
    
    # Error tracking: stop thread if too many errors occur
    consecutive_errors = 0
    max_consecutive_errors = 10

    while is_running and device_connected:
        try:
            # Check if serial port is still valid and open
            if not serial_port or not serial_port.is_open:
                print("[SERIAL] Port disconnected")
                break

            # Check if there's data waiting to be read
            if serial_port.in_waiting > 0:
                try:
                    # Read one line from serial port
                    raw_line = serial_port.readline()
                    print(f"[DEBUG] Raw bytes: {raw_line!r}")
                    
                    # Decode bytes to string, ignoring invalid UTF-8 characters
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue

                    print(f"[DEBUG] Line: {line}")
                    
                    # Parse the line to extract sensor data
                    sensor_types, values = parse_sensor_data(line)
                    print(f"[DEBUG] Parsed: {sensor_types}, {values}")

                    if sensor_types:
                        # Reset error counter on successful parse
                        consecutive_errors = 0

                        # Handle multi-value sensors (accel/gyro have 3 values each)
                        if isinstance(sensor_types, tuple):
                            for sensor_type, value in zip(sensor_types, values):
                                current_readings[sensor_type] = value
                                data_buffer[sensor_type].append(value)
                                reading_cycle[sensor_type] = value
                        # Handle single-value sensors (temp, pressure, altitude)
                        else:
                            current_readings[sensor_types] = values
                            data_buffer[sensor_types].append(values)
                            reading_cycle[sensor_types] = values

                        now = time.time()
                        # Emit to frontend only when we have a complete reading cycle
                        # and enough time has passed (rate limiting to 10 Hz)
                        if (
                            all(v is not None for v in reading_cycle.values())
                            and now - last_emit_time >= 0.1
                        ):
                            if device_connected:
                                try:
                                    # Emit complete sensor reading to all connected web clients
                                    with app.app_context():
                                        socketio.emit(
                                            "sensor_update",
                                            {"readings": current_readings.copy()},
                                            to=None,  # Broadcast to all clients
                                        )
                                except Exception as emit_err:
                                    print(f"[SOCKET] Emit error: {emit_err}")

                            # Reset reading cycle to wait for next complete set
                            reading_cycle = {
                                "temperature": None,
                                "pressure": None,
                                "altitude": None,
                                "accel_x": None,
                                "accel_y": None,
                                "accel_z": None,
                                "gyro_x": None,
                                "gyro_y": None,
                                "gyro_z": None,
                            }
                            last_emit_time = now

                except UnicodeDecodeError:
                    # Ignore lines with invalid encoding
                    pass
                except ValueError as e:
                    print(f"[PARSE] Value error: {e}")
                    consecutive_errors += 1
            else:
                # No data available, sleep briefly to avoid busy-waiting
                time.sleep(0.01)

        except (OSError, AttributeError) as e:
            # Handle serial port errors (disconnection, port not available, etc.)
            consecutive_errors += 1
            print(f"[SERIAL] Error ({consecutive_errors}/{max_consecutive_errors}): {e}")
            if consecutive_errors >= max_consecutive_errors:
                print("[SERIAL] Too many errors, stopping reader thread")
                break
            time.sleep(0.1)

        except Exception as e:
            # Catch-all for unexpected errors
            consecutive_errors += 1
            print(f"[SERIAL] Unexpected error ({consecutive_errors}): {type(e).__name__}: {e}")
            if consecutive_errors >= max_consecutive_errors:
                print("[SERIAL] Critical error, stopping reader thread")
                break
            time.sleep(0.5)


@app.route("/")
def index():
    """Serve the main dashboard page with aggressive cache busting."""
    resp = render_template("index.html")
    return resp, 200, {
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
    }


@app.route("/api/data")
def get_data():
    """
    REST API endpoint to get current readings and historical data.
    
    Returns:
        JSON with current sensor values and last 300 readings of each sensor
    """
    return jsonify(
        {
            "readings": current_readings,
            "history": {
                "temperature": list(data_buffer["temperature"]),
                "pressure": list(data_buffer["pressure"]),
                "altitude": list(data_buffer["altitude"]),
                "accel_x": list(data_buffer["accel_x"]),
                "accel_y": list(data_buffer["accel_y"]),
                "accel_z": list(data_buffer["accel_z"]),
                "gyro_x": list(data_buffer["gyro_x"]),
                "gyro_y": list(data_buffer["gyro_y"]),
                "gyro_z": list(data_buffer["gyro_z"]),
            },
        }
    )


@socketio.on("connect")
def handle_connect():
    """Handle new WebSocket client connection - send initial handshake and current data."""
    print("[SOCKET] Client connected")
    emit("connection_response", {"data": "Connected to Halcyon"})
    emit("readings_update", current_readings)


@socketio.on("disconnect")
def handle_disconnect():
    """Handle WebSocket client disconnection."""
    print("[SOCKET] Client disconnected")


@socketio.on("connect_device")
def handle_connect_device(data):
    """
    Handle request from frontend to connect to ESP32 via serial port.
    
    Opens serial connection, starts background reading thread, and notifies
    frontend of success/failure.
    
    Args:
        data (dict): Expected format {"port": "COM6"}
    """
    import serial as pyserial
    print("[CONNECT_DEVICE] serial module:", pyserial, getattr(pyserial, "__file__", None))
    print("[CONNECT_DEVICE] has Serial:", hasattr(pyserial, "Serial"))
    ...
    global serial_port, is_running, reading_thread, current_readings, device_connected

    # Extract COM port from request (defaults to COM6)
    port = data.get("port", "COM6")
    print(f"[SOCKET] connect_device requested on {port}")
    

    try:
        # Close any existing serial connection before opening new one
        if serial_port and serial_port.is_open:
            try:
                serial_port.close()
            except Exception as close_err:
                print(f"[SERIAL] Error closing previous port: {close_err}")

        # Open serial port at 115200 baud (must match ESP32 firmware)
        print(f"[SERIAL] Opening {port} @ 115200...")
        serial_port = pyserial.Serial(port, 115200, timeout=1)

        if not serial_port.is_open:
            raise IOError(f"Failed to open {port}")

        print(f"[SERIAL] Connected to {port}")
        is_running = True
        device_connected = True
        current_readings["status"] = f"Connected to {port}"

        # Start background thread to read from serial port
        reading_thread = threading.Thread(target=read_serial, daemon=True)
        reading_thread.start()
        print("[SERIAL] Reader thread started")

        # Notify all connected web clients of successful connection
        socketio.emit(
            "connection_status",
            {"status": "connected", "port": port},
            to=None,
        )

    except FileNotFoundError:
        # COM port doesn't exist on system
        device_connected = False
        msg = f"Port {port} not found. Check COM port and try again."
        current_readings["status"] = msg
        print(f"[ERROR] {msg}")
        socketio.emit(
            "connection_status", {"status": "failed", "error": msg}, to=None
        )

    except PermissionError:
        # Port is already open in another application (Arduino IDE, PuTTY, etc.)
        device_connected = False
        msg = f"Port {port} is already in use. Close other apps and try again."
        current_readings["status"] = msg
        print(f"[ERROR] {msg}")
        socketio.emit(
            "connection_status", {"status": "failed", "error": msg}, to=None
        )

    except Exception as e:
        # Catch-all for other connection errors
        device_connected = False
        msg = f"Connection failed: {e}"
        current_readings["status"] = msg
        print(f"[ERROR] {msg}")
        socketio.emit(
            "connection_status", {"status": "failed", "error": msg}, to=None
        )


@socketio.on("disconnect_device")
def handle_disconnect_device():
    """
    Handle request from frontend to disconnect from ESP32.
    
    Stops reading thread, closes serial port, and notifies frontend.
    """
    global serial_port, is_running, current_readings, device_connected

    print("[SOCKET] disconnect_device requested")

    # Stop reading thread loop
    device_connected = False
    is_running = False

    # Close serial port
    if serial_port and serial_port.is_open:
        try:
            serial_port.close()
        except Exception as e:
            print(f"[SERIAL] Error closing port: {e}")

    # Update status and notify frontend
    current_readings["status"] = "Disconnected"
    socketio.emit("connection_status", {"status": "disconnected"}, to=None)


if __name__ == "__main__":
    # Start Flask server with Socket.IO
    # Listen on all network interfaces (0.0.0.0) at port 9000
    # Accessible at http://localhost:9000 or http://<your-ip>:9000
    print("[SERVER] Starting Halcyon dashboard on http://0.0.0.0:9000")
    socketio.run(app, debug=False, host="0.0.0.0", port=9000)
