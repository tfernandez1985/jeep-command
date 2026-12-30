# Jeep Command for the Raspberry Pi

The **10–10.1-inch Pi touchscreen** is the dashboard. The Pi connects wirelessly to your existing ESP32 for the accessory lights. The OBD2 adapter and NESDR plug into the Pi by USB. Trail Map uses offline aerial imagery and the Pi's USB GPS. The optional MPU-6050 provides pitch and roll.

## Update your touchscreen

1. Download this repository using **Code → Download ZIP** while online, then copy it to the Pi. Close Jeep Command. Extract the ZIP, open Terminal in the extracted **jeep-command-main** folder and run:

   ```sh
   python3 pi/touchscreen/install.py
   ```

   For a fresh Pi or an older installation, extract the full **Jeep_Command_Pi_Desktop.zip** package and run `bash install.sh` in its extracted application folder. Both installers select standalone touchscreen mode. They preserve the offline maps, saved OBD port and existing ESP32 credentials.
2. On the Pi, join the ESP32's **JEEP-COMMAND** Wi-Fi network. Launch the **Jeep Command** desktop icon. Under **Settings → Wireless ESP32 relays**, enter the ESP32 address (usually `192.168.4.1`) and its existing controller token, then tap **Save controller**. Use the Wi-Fi password to join the network and the controller token in the app.
3. Open **Home** or **Accessories**. Light Bar, Rock Lights and Front Pods correspond to the first three ESP32 channels. Rear Pods enables when the installed firmware accepts the fourth channel. The connection check uses only OFF commands. The ESP32 remains wired to the relay board.
4. Under **Settings → USB OBD adapter**, choose the Pi's USB adapter and baud, save, and reopen Jeep Command. Turn the ignition on for engine data. For the NESDR, open **Aircraft → Start receiver**. First-time USB permissions and antenna instructions are in the full Pi package.
5. **Trail Map** runs on the Pi with its saved Texas imagery. GPS fixes come from gpsd and tilt from a compatible I2C sensor. The screen shows a dash when data is unavailable.

For the separate tablet configuration, see [optional iPad setup](IPAD.md). The [Android USB dashboard](https://tfernandez1985.github.io/jeep-command/?legacy=1) remains available.
