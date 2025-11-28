# Halcyon Flight Computer

Real-time environmental monitoring system using BMP280 sensor with web-based dashboard.

## Project Structure

```
Halcyon Flight Computer/
├── src/
│   ├── main.cpp                    # Firmware for Heltec ESP32 V3 microcontroller
│   ├── app.py                      # Flask web server and Socket.IO backend
│   ├── requirements_web.txt        # Python dependencies
│   └── templates/
│       └── index.html              # Web dashboard UI with real-time charts
├── platformio.ini                  # PlatformIO project configuration
└── README.md                        # This file
```

## Hardware

- **Microcontroller**: Heltec WiFi LoRa 32 V3 (ESP32-S3)
- **Sensor**: Adafruit BMP280 (Temperature, Pressure, Altitude)
- **Communication**: USB Serial (115200 baud)

### Pin Configuration

- **I2C SDA**: GPIO 41
- **I2C SCL**: GPIO 42
- **Onboard LED**: GPIO 35

## Setup Instructions

### 0. Prerequisites

**Install PlatformIO:**
- Install [VS Code](https://code.visualstudio.com/)
- Install the [PlatformIO IDE extension](https://platformio.org/install/ide?install=vscode) from VS Code marketplace
- Or install [PlatformIO Core (CLI)](https://docs.platformio.org/en/latest/core/installation/index.html) if you prefer command-line only

### 1. Firmware Upload

```bash
# Navigate to project directory
cd "Halcyon Flight Computer"

# Build and upload firmware
pio run -t upload

# Monitor serial output
pio device monitor -b 115200
```

### 2. Python Backend Setup

```bash
# Navigate to src directory
cd src

# Install Python dependencies
pip install -r requirements_web.txt

# Start the web server
python app.py
```

### 3. Access Dashboard

Open your web browser and navigate to:
```
http://localhost:5000
```

## Usage

1. **Connect to Device**:
   - Select COM port from dropdown (usually COM6)
   - Click "Connect" button

2. **View Real-Time Data**:
   - Current readings displayed in top cards
   - Charts show last 50 data points per sensor
   - Data updates every 100ms

3. **Disconnect**:
   - Click "Disconnect" button to close serial connection

## Data Format

Firmware sends data in the following format:
```
Temp: 20.79 °C
Pressure: 900.04 hPa
Altitude: 988.27 m
-------------------------------
```

## Web Dashboard Features

- **Real-time Graphs**: Temperature, Pressure, Altitude
- **Live Readings**: Current values in large, easy-to-read format
- **Connection Status**: Indicator showing connected/disconnected state
- **Responsive Design**: Works on desktop and tablet browsers

## Technical Details

### Backend (Flask + Socket.IO)

- Reads serial data from microcontroller
- Batches complete sensor cycles (all 3 readings together)
- Throttles updates to 100ms intervals
- Broadcasts updates to all connected clients
- Maintains 300-sample history per sensor

### Frontend (HTML5 + Chart.js)

- Establishes WebSocket connection to backend
- Receives real-time sensor updates
- Maintains rolling window of 50 data points
- Updates charts without animation for smooth display

## Troubleshooting

### Device Not Found
- Check USB cable connection
- Verify COM port in Device Manager
- Install CH340/CP210x USB drivers if needed

### No Data Appearing
- Verify firmware is uploaded (`pio run -t upload`)
- Check serial monitor: `pio device monitor -b 115200`
- Ensure Flask server is running (`python app.py`)
- Verify correct COM port selected in dashboard

### Connection Blocked
- Ensure PlatformIO Monitor is closed
- Only one application can access COM port at a time

## Dependencies

### Python Packages
- Flask 3.0.0 - Web framework
- Flask-SocketIO 5.5.1 - Real-time communication
- pyserial 3.5 - Serial port communication
- python-socketio 5.15.0 - Socket.IO protocol
- python-engineio 4.12.3 - Socket.IO transport

### Arduino Libraries
- Adafruit BMP280 Library (2.6.8+)
- Adafruit Unified Sensor (1.1.13+)

## Notes

- Sampling rate: 100ms (10 samples per second)
- Chart display: Last 50 data points
- History buffer: Last 300 readings per sensor
- Update throttle: 100ms to balance responsiveness and CPU usage
