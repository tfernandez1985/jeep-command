JEEP COMMAND — GITHUB PAGES OFFLINE INSTALLABLE DASHBOARD
1. Create a NEW public GitHub repository named jeep-command (separate from TerraTrace).
2. Extract this ZIP. Upload the five app files at the repository ROOT:
   index.html, manifest.webmanifest, sw.js, icon-192.png, icon-512.png.
   This README is optional.
3. In repository Settings > Pages, choose Deploy from a branch,
   main, / (root), then Save. Wait for GitHub to publish.
4. On Samsung tablet, open the published HTTPS Pages URL in Chrome.
   Example: https://YOUR-USERNAME.github.io/jeep-command/
   Do not open the raw file, ZIP, content:// path, or GitHub repository viewer.
5. Dashboard Settings: wait for Offline copy ready; tap Install Jeep Command
   or Chrome menu > Add to Home screen > Install app.
   Tap Verify offline copy. Enable GPS and tilt once and allow permissions.
6. Turn off internet connection (keep Wi-Fi enabled for ESP32 when needed)
   and reopen from icon. If the app launches, it is cached locally.
   Cache may be lost if site data is cleared or evicted; reconnect to restore.
   No cloud service collects GPS. No online maps included.
7. For updates, modify the app files and increment the cache version in
   sw.js AND the matching version in index.html; deploy, reopen while online.
   Never publish your actual controller tokens, passwords or location logs.
   GitHub Pages is public. The included sketch has placeholders only.

Sensor values depend on actual tablet permissions and fix. External USB GPS
is NOT implemented by this version. USB OBD-II requires WebUSB-compatible
FTDI hardware and Android OTG. ESP32 uses local Wi-Fi, no WAN necessary,
but HTTPS-to-local-HTTP requests may require Chrome's Local Network Access
permission; older Chrome may block them. Actual tablet and controller
connections are not verified. No simulated telemetry is provided.
