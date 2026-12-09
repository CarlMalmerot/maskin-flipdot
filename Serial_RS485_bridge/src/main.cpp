#include <Arduino.h>

// USB <-> RS-485 bridge for ESP32 DevKit V4 + MAX485 module.
//
// Wiring (MAX485 module):
//   DI  <- GPIO17 (UART2 TX)
//   RO  -> GPIO16 (UART2 RX)
//   DE + RE (tied together) <- GPIO4  (HIGH = transmit, LOW = receive)
//   VCC -> 3.3V (or 5V, but then RO needs a level shift/divider to GPIO16)
//   GND -> GND

// Must match the baud rate the PC opens the port at (MobitecDisplay.py uses 4800):
// the DevKit's USB chip passes bytes on to the ESP32 at the PC's rate.
constexpr uint32_t USB_BAUD    = 4800;
constexpr uint32_t RS485_BAUD  = 4800;
constexpr int      RS485_RX    = 16;
constexpr int      RS485_TX    = 17;
constexpr int      RS485_DE_RE = 4;

static uint8_t buf[256];

void setup() {
  pinMode(RS485_DE_RE, OUTPUT);
  digitalWrite(RS485_DE_RE, LOW);  // start in receive mode

  Serial.begin(USB_BAUD);
  Serial2.begin(RS485_BAUD, SERIAL_8N1, RS485_RX, RS485_TX);
}

void loop() {
  // USB -> RS-485
  size_t n = Serial.available();
  if (n > 0) {
    n = Serial.readBytes(buf, min(n, sizeof(buf)));
    digitalWrite(RS485_DE_RE, HIGH);  // enable driver
    Serial2.write(buf, n);
    Serial2.flush();                  // wait until last bit has left the UART
    digitalWrite(RS485_DE_RE, LOW);   // back to receive
  }

  // RS-485 -> USB (for replies / debugging)
  n = Serial2.available();
  if (n > 0) {
    n = Serial2.readBytes(buf, min(n, sizeof(buf)));
    Serial.write(buf, n);
  }
}
