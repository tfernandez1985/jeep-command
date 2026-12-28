JEEP COMMAND — ANDROID + 13-INCH iPAD PRO (v2)
2016 Wrangler JKU | Existing design and accessory buttons retained.

CHOOSE HOW TO CONNECT
A. Samsung tablet: USB adapter directly to tablet; use existing GitHub Pages site.
B. iPad Pro 13": USB adapter connected to Raspberry Pi; tablet opens the
   dashboard served locally by the Pi. No internet needed after setup.
C. Both tablets: connect both to the same Wi-Fi and open the Pi dashboard.
   Only one device can physically own the USB OBD adapter at a time.
   Safari/iPadOS does not support this dashboard's WebUSB FTDI interface.

A — UPDATE GITHUB PAGES / ANDROID
1. Extract this archive. Replace the five APP files at your existing
   jeep-command repository ROOT (index.html, manifest.webmanifest, sw.js,
   icon-192.png, icon-512.png). Keep the Pi folder on your Pi, not GitHub.
   Do not publish private tokens or certificates.
2. After Pages deploys, open the same HTTPS website in Chrome while online.
   Reload twice if necessary; Settings should show 500000 baud as the first
   option and the Connect Pi Wi-Fi button. Old offline copies may require
   closing and reopening the app or clearing its cached site data.
3. Plug your ELM327/FTDI into the Jeep and tablet. Close Serial USB Terminal
   so Chrome can claim the USB device; turn ignition to RUN.
4. Settings: select 500000 baud, tap Connect USB and choose your FTDI device.
   AUTO-RECONNECT uses an already authorized FTDI device; browser permission
   may need to be regranted. Disconnect OBD disables reconnection until the
   next manual connection. Chrome stores connection preferences locally.
5. Diagnostics shows live data and an OBD connection log; wait for ECU data.
   Install/update as before via Chrome Add to Home Screen / Install app.
6. If no data, verify adapter power, OTG, ignition and FTDI permissions.

B / C — RASPBERRY PI (iPAD OR BOTH TABLETS)
1. Copy the ENTIRE extracted folder to the Pi. Raspberry Pi OS and Python 3
   are required; no pip packages. The standard Linux FTDI driver is used.
2. Join the Pi and tablet(s) to the same password-protected local Wi-Fi.
   For existing ESP32 lights, join all three to the ESP32 AP or another
   private network that permits clients to reach one another. Keep the
   existing ESP32 auxiliary-light firmware and token; no reflashing needed
   if its /api/state, /api/relay and /api/all-off endpoints already work.
3. Plug the USB adapter into the Pi and OBD port; turn ignition to RUN.
4. On the Pi, open Terminal in the extracted folder:
      hostname -I
      python3 pi/jeep_bridge.py --http --relay-ip 192.168.4.1
   Substitute the actual ESP32 IP, or omit --relay-ip for OBD-only mode.
   If auto USB detection fails: add --serial /dev/ttyUSB0 (verify it first).
   If permission is denied, run sudo usermod -aG dialout "$USER", log out
   and back in, then retry. Don't run the bridge as root.
5. On either tablet, in Safari or Chrome, enter the Pi IP from hostname -I:
      http://YOUR_PI_IP:8080/
   In Settings choose Connect Pi Wi-Fi if it does not connect automatically.
   This quick test supports OBD and relay control; HTTP may block location,
   motion sensors and offline web-app installation.
6. Turn ignition on. Check Diagnostics. For lights, type the ESP32 token
   in Settings and tap Connect controller. Use only noncritical auxiliary
   outputs. The Pi forwards bounded relay requests to the configured ESP32.
   No web client receives the Pi serial port or arbitrary command access.
7. Continue with trusted HTTPS below for full browser features.

FULL iPAD MODE — TRUSTED HTTPS
Use this only on your own Pi and private network. The certificate-authority
key stays on the Pi. Installing an additional trusted CA is a security
decision: trust only the CA you generated yourself; remove it when no
longer using this setup. Never share the private CA/server keys.
1. Reserve your Pi's local IP so it remains stable. Replace YOUR_PI_IP below
   with that private IP. From the extracted folder on the Pi run:
      bash pi/make_certificate.sh YOUR_PI_IP
2. Copy ONLY pi/certs/JeepCommand-CA.cer to the iPad by trusted local transfer
   (not a public website); open the received certificate and install its
   profile in Settings. Then Settings > General > About > Certificate Trust
   Settings, enable full trust for your Jeep Command Local CA.
   Apple guidance: https://support.apple.com/en-us/102390
   Android may also need to install this certificate as a user CA if using
   the Pi HTTPS address; use the Samsung device's certificate settings.
   Do not use any third-party CA or bypass browser security warnings.
3. Stop the quick-test bridge with Ctrl+C. Start the trusted HTTPS bridge:
      python3 pi/jeep_bridge.py --relay-ip 192.168.4.1
4. On the tablet visit https://YOUR_PI_IP:8443/ . The address MUST match the
   certificate. If the IP changes, regenerate the server certificate using
   the same script and update your home-screen bookmark. Certificates
   expire: rerun the script before the one-year server certificate expires.
5. On the iPad: Safari Share > Add to Home Screen > Open as Web App (when
   available) > Add. Open the icon in landscape. Allow local-network
   access if asked. In Settings, manually enable GPS and tilt as needed;
   iPadOS may require a tap to grant motion access after reopening.
6. On Samsung: open the same Pi URL in Chrome, optionally install it.
   Use either Pi Wi-Fi on both or Android direct USB on the GitHub version,
   never try to use the same plugged-in adapter in two places at once.
7. Leave the Python program running while using the Pi dashboard. If desired
   later, configure the command as a service on boot under your normal user.
   Do not expose ports 8080/8443 or the ESP32 to the public internet.

DISPLAY
13-inch iPad Pro: 2752 x 2064 physical pixels (4:3), typical logical
landscape 1376 x 1032. Dashboard preserves the original artwork's shape;
on taller landscape viewports the extra area is used for speed, engine load,
throttle and intake temperature. Android landscape retains original layout.
Browser chrome, Display Zoom and Split View change space; layout fits actual
viewport and safe areas. Rotate to landscape for the intended dashboard.

OBD SPEC
FTDI (0403:6001), 500000 baud default, 8-N-1, no flow control, DTR/RTS on.
ATZ / ATE0 / ATL0 / ATSP6 / ATS1 / ATH1, then mode 01 read-only PIDs.
CAN protocol 6 is 11-bit 500 kbps, separate from USB baud.
Engine module 7E8 is preferred, first valid response used if absent.
Supported: RPM, speed, coolant, fuel, calculated engine load, throttle,
intake air and adapter voltage. No invented values; TPMS, drive mode,
oil/transmission gauges remain unavailable. Live values expire after about
6.5 seconds. The connection retries after adapter failures when enabled.
Pi continually reads OBD while powered; shut it down safely when parking
for extended periods to avoid battery drainage. Use proper fused vehicle
power and avoid obstructing vehicle controls or sightlines.
GPS requires the tablet to supply location; Wi-Fi-only tablets may not
have onboard GNSS. Tilt requires sensor permission and level calibration.

VALIDATION
The bridge was tested against a pseudo-terminal ELM327 response fixture
with competing ECU replies; parser preferred engine ECU 7E8 and decoded
1385 RPM, 104 F coolant, 14.7 V. Browser JS syntax and FTDI frame handling
were checked separately. Real FTDI hardware, Jeep, Pi and displays must
be tested on the physical devices; no real vehicle/accessory operation
was performed during development.
