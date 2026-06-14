# Stepcraft CNC Raspberry Pi Pinout

Here is the verified layout for the 8-wire connection between the Raspberry Pi and the Stepcraft CNC connector.

## Primary Connections
*   **X-Step:** Physical Pin 15 (BCM 22)
*   **X-Dir:** Physical Pin 13 (BCM 27)
*   **Y-Step:** Physical Pin 21 (BCM 9)
*   **Y-Dir:** Physical Pin 19 (BCM 10)
*   **Z-Step:** Physical Pin 29 (BCM 5)
*   **Z-Dir:** Physical Pin 23 (BCM 11)
*   **Limit Switches (Reference Switch XYZ):** Physical Pin 24 (BCM 8)
*   **Ground (GND):** Physical Pin 14 (or any Pi GND pin)

## Notes
*   **Enable Pin:** Not required on the Pi side. The drivers are hardwired to be enabled as long as the machine has power.
*   **Limit Switch Logic:** In `CNC.hal`, this pin must be inverted (`pin-24-in-not`) to prevent false E-STOPS, assuming the switch is Normally Closed.
*   **Background Services:** Remember to stop `startup.service` and run `halrun -U` if you ever need to use Python test scripts directly, otherwise the `hal_pi_gpio` driver will block the pins!
