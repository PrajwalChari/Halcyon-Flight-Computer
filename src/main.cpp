#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BMP280.h>
#include <Adafruit_MPU6050.h>

// I2C pin definitions for Heltec ESP32 V3
#define SDA_PIN 41
#define SCL_PIN 42

// Sensors
Adafruit_BMP280 bmp;       // I2C BMP280
Adafruit_MPU6050 mpu;      // I2C MPU6050

// LED pin for Heltec ESP32 V3 onboard LED
#define LED_PIN 35

void setup() {
  // Initialize serial communication at 115200 baud
  // This matches the baud rate expected by the Python dashboard
  Serial.begin(115200);
  delay(200);

  // Initialize I2C bus with custom pins (only once for both sensors)
  Wire.begin(SDA_PIN, SCL_PIN);

  // ---------- BMP280 INIT ----------
  Serial.println("Initializing BMP280...");
  if (!bmp.begin(0x76)) {
    Serial.println("BMP280 NOT FOUND at 0x76!");
    Serial.println("Trying 0x77...");
    if (!bmp.begin(0x77)) {
      Serial.println("BMP280 NOT FOUND at 0x77 either!");
      while (1) delay(10);
    }
  }

  // Configure BMP280 sampling modes
  // Balances accuracy with power consumption
  bmp.setSampling(
      Adafruit_BMP280::MODE_NORMAL,
      Adafruit_BMP280::SAMPLING_X2,    // Temperature oversampling: 2x
      Adafruit_BMP280::SAMPLING_X16,   // Pressure oversampling: 16x (high precision)
      Adafruit_BMP280::FILTER_X16,     // IIR filter coefficient: 16
      Adafruit_BMP280::STANDBY_MS_500  // Standby time between measurements
  );

  Serial.println("BMP280 initialized!");

  // ---------- MPU6050 INIT ----------
  Serial.println("Initializing MPU6050...");
  if (!mpu.begin(0x68)) {   // AD0 tied to GND → 0x68
    Serial.println("MPU6050 NOT FOUND at 0x68!");
    while (1) delay(10);
  }

  // Configure MPU6050 measurement ranges
  mpu.setAccelerometerRange(MPU6050_RANGE_4_G);     // ±4G accelerometer range
  mpu.setGyroRange(MPU6050_RANGE_500_DEG);          // ±500°/s gyroscope range
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);       // 21 Hz low-pass filter

  Serial.println("MPU6050 initialized!");

  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  // ---------- BMP280 READ ----------
  float temperature = bmp.readTemperature();       // Degrees Celsius
  float pressure_hPa = bmp.readPressure() / 100.0; // Convert Pa to hPa
  float altitude_m = bmp.readAltitude(1013.25);    // Meters (uses standard sea-level pressure)

  // Format and transmit temperature reading
  Serial.print("Temp: ");
  Serial.print(temperature);
  Serial.println(" °C");

  // Format and transmit pressure reading
  Serial.print("Pressure: ");
  Serial.print(pressure_hPa);
  Serial.println(" hPa");

  // Format and transmit altitude reading
  Serial.print("Altitude: ");
  Serial.print(altitude_m);
  Serial.println(" m");

  // ---------- MPU6050 READ ----------
  sensors_event_t a, g, temp;
  mpu.getEvent(&a, &g, &temp);

  // Format and transmit acceleration readings (all axes on one line for parsing)
  Serial.print("Accel X: ");
  Serial.print(a.acceleration.x);
  Serial.print(" m/s^2, Y: ");
  Serial.print(a.acceleration.y);
  Serial.print(" m/s^2, Z: ");
  Serial.print(a.acceleration.z);
  Serial.println(" m/s^2");

  // Format and transmit gyroscope readings (all axes on one line for parsing)
  Serial.print("Gyro X: ");
  Serial.print(g.gyro.x);
  Serial.print(" rad/s, Y: ");
  Serial.print(g.gyro.y);
  Serial.print(" rad/s, Z: ");
  Serial.print(g.gyro.z);
  Serial.println(" rad/s");

  // Quick blink to show loop is alive
  digitalWrite(LED_PIN, HIGH);
  delay(50);
  digitalWrite(LED_PIN, LOW);

  // Separator for readability in serial output
  Serial.println("-------------------------------");

  // Sampling interval: 100ms = 10 samples per second (~10Hz)
  // Adjust for faster/slower readings as needed
  delay(10);
}
