# Breadboard wiring (two half-size breadboards)

**bb1** holds the button, flow sensor, relay, buzzer and valve LED. **bb2** holds the three status LEDs (red/yellow/green) and the LCD (SDA col 29, SCL col 30, by jumper wires). bb2 gets GND and 5V from bb1 by two rail jumpers.

Rails: top `+` = 5V, top `-` = GND, bottom `+` = 3V3.
Rows a–e of a column are one net, rows f–j another. Each ESP32 signal enters the
bottom half (row j) and a short jumper (f→e) carries it to the top half, where the parts connect.

| Column | Signal | ESP32 pin |
|---|---|---|
| 2 | Button (other leg to GND rail) | GPIO14 |
| 4 | Flow sensor OUT | GPIO27 |
| 6 | Relay IN | GPIO26 |
| 8 | Buzzer + (− to GND rail) | GPIO25 |
| 11 | Relay NC → 220Ω → valve LED anode | none |
| bb2: 3→9 | Red LED via 220Ω | GPIO23 |
| 20 / 22 | LCD SDA / SCL | GPIO21 / GPIO22 |
| bb2: 12→18 | Yellow LED via 220Ω | GPIO19 |
| bb2: 21→27 | Green LED via 220Ω | GPIO18 |

Each LED resistor has one leg in its breadboard column (from the ESP32 pin) and the other leg wired directly to the LED anode; LED cathodes go to the GND rail.

Sensor, relay and LCD VCC/GND go to the 5V / GND rails; relay COM goes to the 3V3 rail.
The real YF-S201 outputs 5V pulses: use a 10k/20k divider on column 4 before GPIO27.


The LED and resistor parts are plugged straight into the breadboard holes (no wires): resistor in row e, LED in row a, cathode wired to the GND rail. This depends on exact part coordinates in `diagram.json`; if a part is moved by hand it must be dropped back on the holes.

Also plugged directly into holes (no wires): the pushbutton (rotated 270°, bb1 columns 21 and 23, GPIO14 on column 21, GND rail wire on column 23), the buzzer (bb1 columns 7 and 8; column 7 to the GND rail, GPIO25 on column 8). The LCD stays above bb2 on jumper wires (SDA col 29, SCL col 30).
