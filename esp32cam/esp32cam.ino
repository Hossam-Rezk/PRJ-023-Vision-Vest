// esp32cam.ino - Vision Vest camera: ESP32-S3-CAM N16R8 streams live video to the laptop.
//
//   http://<ip>/stream   MJPEG video (the laptop reads this)
//   http://<ip>/capture  one JPEG picture
//   http://<ip>/status   JSON: sensor, frame size, fps, Wi-Fi signal, free memory, errors
//   http://<ip>/         a small test page with the stream
//
// The laptop finds the camera by itself: every 2 s the board broadcasts a "cam_hello" UDP packet
// with its stream URL to port 5005. Errors are broadcast the same way so they reach the laptop log.
//
// Cloud dashboard: when a cloud address is set, a background task also uploads a frame every
// CLOUD_FRAME_MS to https://<your-app>.vercel.app/api/cam?vest=<VEST_ID>, plus a status packet and the
// errors every few seconds. The phone or laptop that opens the dashboard runs YOLO.
//
// Settings (Wi-Fi name and password, cloud address, vest ID) are kept in the board's flash (NVS), so one
// firmware fits every vest. The setup page https://vision-vest.vercel.app/setup.html flashes this sketch
// and then sets them over USB serial (115200 baud), one line each:
//   VV-CONFIG {"ssid":"...","pass":"...","cloud":"https://...","vest":"vest-1"}   -> VV-OK, then restart
//   VV-INFO                                                                       -> VV-INFO {...}
// secrets.h is optional: when it is there (setup.bat wifi), its values are used until VV-CONFIG is sent.
//
// Board settings (setup.bat sets them for you; for the Arduino IDE see README.md):
//   Board "ESP32S3 Dev Module", Flash Size 16MB, PSRAM "OPI PSRAM", Partition "Huge APP",
//   USB CDC On Boot "Disabled", upload through the programmer base board (CH340, micro-USB).
//
// The Wi-Fi name and password: from the setup page (stored in flash), or from secrets.h (setup.bat).

#include <WiFi.h>
#include <WiFiUdp.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include "esp_camera.h"
#include "esp_http_server.h"
#if __has_include("secrets.h")
#include "secrets.h"
#endif
#include "camera_pins.h"

#ifndef WIFI_SSID            // no secrets.h: the setup page sets everything over USB serial
#define WIFI_SSID ""
#endif
#ifndef WIFI_PASSWORD
#define WIFI_PASSWORD ""
#endif
#ifndef CLOUD_URL            // an older secrets.h without the cloud lines
#define CLOUD_URL "https://vision-vest.vercel.app"
#endif
#ifndef VEST_ID
#define VEST_ID "vest-1"
#endif
#define FW_VERSION "1.3"

// =========================================================================== SETTINGS
// Frame size: FRAMESIZE_QVGA (320x240) is fastest and uses the least power,
// FRAMESIZE_VGA (640x480) gives YOLO more detail. The laptop shrinks the picture to 320 anyway.
#define CAM_FRAME_SIZE   FRAMESIZE_VGA
#define CAM_JPEG_QUALITY 14          // 10 = best picture, 30 = smallest. 12-16 is a good range.
#define CAM_XCLK_HZ      20000000    // camera clock. Lower to 10000000 if the picture has stripes.
#define CAM_VFLIP        0           // 1 = turn the picture upside down (camera mounted upside down)
#define CAM_HMIRROR      0           // 1 = mirror left/right
#define MAX_FPS          15          // stream limit: more fps = more current from the battery

// Wi-Fi transmit power. Lower = less current and fewer brown-out resets on a small boost converter.
// WIFI_POWER_19_5dBm (strongest), WIFI_POWER_15dBm, WIFI_POWER_11dBm, WIFI_POWER_8_5dBm
#define WIFI_TX_POWER    WIFI_POWER_15dBm

#define HOSTNAME         "visionvest-cam"   // also reachable as http://visionvest-cam.local
#define LAPTOP_PORT      5005               // same as laptop/settings.py and pico/config.py
#define ANNOUNCE_MS      2000
#define LED_BRIGHTNESS   6                  // onboard RGB LED, 0-255. Keep low: it costs current.

// Cloud upload (only when the cloud address is not empty)
#define CLOUD_FRAME_MS   400                // one frame every 400 ms = 2.5 frames/s (each is one HTTPS request)
#define CLOUD_HELLO_MS   5000               // status packet + errors
#define CLOUD_MAX_JPEG   (250 * 1024)       // bigger frames are skipped
// ===========================================================================

WiFiUDP udp;
httpd_handle_t server = nullptr;
volatile bool cameraOk = false;
volatile bool cameraStarting = true;        // the sensor is started in the background (cameraTask)
uint16_t sensorPid = 0;
const char *sensorName = "none";
volatile uint32_t frames = 0;
volatile bool streaming = false;
float fps = 0;
uint32_t seqNo = 0;
String lastError = "";
uint32_t errorCount = 0;
String cfgSsid, cfgPass, cfgCloud, cfgVest;   // the settings in use (flash, else secrets.h)
volatile uint32_t cloudOkMs = 0;            // millis() of the last frame the cloud accepted
volatile uint32_t cloudFrames = 0;
SemaphoreHandle_t errLock = nullptr;
String cloudErrors[5];                      // errors waiting to be sent to the cloud
int cloudErrorCount = 0;

// ---------------------------------------------------------------- status LED
void led(uint8_t r, uint8_t g, uint8_t b) {
#if LED_PIN >= 0
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  rgbLedWrite(LED_PIN, r, g, b);
#else
  neopixelWrite(LED_PIN, r, g, b);
#endif
#endif
}

// ---------------------------------------------------------------- UDP messages
void sendPacket(const char *type, const String &values, const String &ok) {
  if (WiFi.status() != WL_CONNECTED) return;
  String pkt = String("{\"type\":\"") + type + "\",\"src\":\"cam\",\"seq\":" + String(++seqNo) +
               ",\"ts\":" + String(millis()) + ",\"values\":" + values + ",\"ok\":" + ok + "}";
  IPAddress bc = WiFi.broadcastIP();
  udp.beginPacket(bc, LAPTOP_PORT);
  udp.print(pkt);
  udp.endPacket();
}

void reportError(const String &msg) {
  errorCount++;
  lastError = msg;
  Serial.println("ERROR: " + msg);
  String m = msg;
  m.replace("\"", "'");
  m.replace("\\", "/");
  sendPacket("error", "{\"msg\":\"" + m + "\"}", "{}");
  if (errLock && xSemaphoreTake(errLock, pdMS_TO_TICKS(50)) == pdTRUE) {
    if (cloudErrorCount < 5) cloudErrors[cloudErrorCount++] = m;
    xSemaphoreGive(errLock);
  }
}

String okJson() {
  return String("{\"camera\":") + (cameraOk ? "true" : "false") + ",\"wifi\":" +
         (WiFi.status() == WL_CONNECTED ? "true" : "false") + "}";
}

void announce() {
  String ip = WiFi.localIP().toString();
  String v = "{\"ip\":\"" + ip + "\",\"url\":\"http://" + ip + "/stream\",\"sensor\":\"" + sensorName +
             "\",\"fps\":" + String(fps, 1) + ",\"rssi\":" + String(WiFi.RSSI()) +
             ",\"streaming\":" + (streaming ? "true" : "false") +
             ",\"psram\":" + String(ESP.getPsramSize() / 1024) + ",\"errors\":" + String(errorCount) + "}";
  sendPacket("cam_hello", v, okJson());
}

// ---------------------------------------------------------------- camera
bool startCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM;  c.pin_d1 = Y3_GPIO_NUM;  c.pin_d2 = Y4_GPIO_NUM;  c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM;  c.pin_d5 = Y7_GPIO_NUM;  c.pin_d6 = Y8_GPIO_NUM;  c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM;  c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM;  c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM;  c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM;  c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = CAM_XCLK_HZ;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = CAM_FRAME_SIZE;
  c.jpeg_quality = CAM_JPEG_QUALITY;
  c.grab_mode = CAMERA_GRAB_LATEST;      // always the newest frame: lowest delay
  if (psramFound()) {
    c.fb_location = CAMERA_FB_IN_PSRAM;
    c.fb_count = 2;
  } else {
    c.fb_location = CAMERA_FB_IN_DRAM;
    c.fb_count = 1;
    c.frame_size = FRAMESIZE_QVGA;
    reportError("PSRAM not found: check the board setting PSRAM = OPI PSRAM. Using 320x240.");
  }
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    reportError("camera init failed (0x" + String(err, HEX) +
                "): check the ribbon cable (contacts down, latch closed) and the pin map in camera_pins.h");
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  sensorPid = s->id.PID;
  switch (sensorPid) {
    case 0x26: sensorName = "OV2640"; break;
    case 0x3660: sensorName = "OV3660"; break;
    case 0x5640: sensorName = "OV5640"; break;
    default: sensorName = "unknown"; break;
  }
  Serial.printf("Camera OK: sensor %s (PID 0x%04X)\n", sensorName, sensorPid);
  s->set_vflip(s, CAM_VFLIP);
  s->set_hmirror(s, CAM_HMIRROR);
  if (sensorPid == 0x3660 || sensorPid == 0x5640) s->set_vflip(s, !CAM_VFLIP);  // these sensors start flipped
  return true;
}

// ---------------------------------------------------------------- web server
#define PART_BOUNDARY "visionvestframe"
static const char *STREAM_TYPE = "multipart/x-mixed-replace;boundary=" PART_BOUNDARY;
static const char *STREAM_BOUNDARY = "\r\n--" PART_BOUNDARY "\r\n";
static const char *STREAM_PART = "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n";

esp_err_t streamHandler(httpd_req_t *req) {
  if (!cameraOk) {
    httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "camera not working, see /status");
    return ESP_FAIL;
  }
  httpd_resp_set_type(req, STREAM_TYPE);
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  char part[80];
  esp_err_t res = ESP_OK;
  streaming = true;
  const uint32_t minGap = 1000 / MAX_FPS;
  uint32_t last = 0;
  while (res == ESP_OK) {
    uint32_t now = millis();
    if (now - last < minGap) { delay(minGap - (now - last)); }
    last = millis();
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) { reportError("frame capture failed"); res = ESP_FAIL; break; }
    size_t hl = snprintf(part, sizeof(part), STREAM_PART, fb->len);
    res = httpd_resp_send_chunk(req, STREAM_BOUNDARY, strlen(STREAM_BOUNDARY));
    if (res == ESP_OK) res = httpd_resp_send_chunk(req, part, hl);
    if (res == ESP_OK) res = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);
    esp_camera_fb_return(fb);
    frames++;
  }
  streaming = false;
  return res;   // the laptop closed the connection or Wi-Fi dropped: it will reconnect
}

esp_err_t captureHandler(httpd_req_t *req) {
  camera_fb_t *fb = cameraOk ? esp_camera_fb_get() : nullptr;
  if (!fb) { httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "no frame"); return ESP_FAIL; }
  httpd_resp_set_type(req, "image/jpeg");
  esp_err_t r = httpd_resp_send(req, (const char *)fb->buf, fb->len);
  esp_camera_fb_return(fb);
  return r;
}

esp_err_t statusHandler(httpd_req_t *req) {
  String j = "{\"sensor\":\"" + String(sensorName) + "\",\"pid\":" + String(sensorPid) +
             ",\"fps\":" + String(fps, 1) + ",\"rssi\":" + String(WiFi.RSSI()) +
             ",\"heap\":" + String(ESP.getFreeHeap()) + ",\"psram_kb\":" + String(ESP.getPsramSize() / 1024) +
             ",\"uptime_s\":" + String(millis() / 1000) + ",\"errors\":" + String(errorCount) +
             ",\"last_error\":\"" + lastError + "\",\"ok\":" + okJson() + "}";
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_send(req, j.c_str(), j.length());
}

esp_err_t indexHandler(httpd_req_t *req) {
  const char *page = "<html><body style='background:#222;color:#eee;font-family:sans-serif'>"
                     "<h3>Vision Vest camera</h3><img src='/stream' style='max-width:100%'>"
                     "<p><a style='color:#9cf' href='/status'>status</a></p></body></html>";
  httpd_resp_set_type(req, "text/html");
  return httpd_resp_send(req, page, strlen(page));
}

void startServer() {
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.server_port = 80;
  cfg.max_uri_handlers = 8;
  cfg.lru_purge_enable = true;          // a new viewer can take over from a dead connection
  if (httpd_start(&server, &cfg) != ESP_OK) { reportError("web server did not start"); return; }
  httpd_uri_t u1 = {"/", HTTP_GET, indexHandler, nullptr};
  httpd_uri_t u2 = {"/stream", HTTP_GET, streamHandler, nullptr};
  httpd_uri_t u3 = {"/capture", HTTP_GET, captureHandler, nullptr};
  httpd_uri_t u4 = {"/status", HTTP_GET, statusHandler, nullptr};
  httpd_register_uri_handler(server, &u1);
  httpd_register_uri_handler(server, &u2);
  httpd_register_uri_handler(server, &u3);
  httpd_register_uri_handler(server, &u4);
}

// ---------------------------------------------------------------- cloud upload (background task)
bool cloudOnline() { return cloudOkMs && millis() - cloudOkMs < 5000; }

String helloJson() {
  String v = "{\"ip\":\"" + WiFi.localIP().toString() + "\",\"url\":\"http://" + WiFi.localIP().toString() +
             "/stream\",\"sensor\":\"" + sensorName + "\",\"fps\":" + String(fps, 1) + ",\"rssi\":" +
             String(WiFi.RSSI()) + ",\"streaming\":" + (streaming ? "true" : "false") + ",\"psram\":" +
             String(ESP.getPsramSize() / 1024) + ",\"errors\":" + String(errorCount) + ",\"cloud_frames\":" +
             String(cloudFrames) + "}";
  String pk = "{\"packets\":[{\"type\":\"cam_hello\",\"src\":\"cam\",\"values\":" + v + ",\"ok\":" + okJson() + "}";
  if (errLock && xSemaphoreTake(errLock, pdMS_TO_TICKS(50)) == pdTRUE) {
    for (int i = 0; i < cloudErrorCount; i++)
      pk += ",{\"type\":\"error\",\"src\":\"cam\",\"values\":{\"msg\":\"" + cloudErrors[i] + "\"}}";
    cloudErrorCount = 0;
    xSemaphoreGive(errLock);
  }
  return pk + "]}";
}

void cloudTask(void *) {
  const String base = cfgCloud;
  const String vestQ = "/api/cam?vest=" + cfgVest;
  const bool tls = base.startsWith("https://");
  WiFiClientSecure secure;
  secure.setInsecure();                    // no certificate store on the board; the data is still encrypted
  WiFiClient plain;
  WiFiClient &client = tls ? (WiFiClient &)secure : plain;
  HTTPClient http;
  http.setReuse(true);                     // keep one connection open: no new TLS handshake per frame
  http.setTimeout(6000);
  http.setConnectTimeout(6000);
  uint8_t *copy = (uint8_t *)(psramFound() ? ps_malloc(CLOUD_MAX_JPEG) : malloc(60 * 1024));
  const size_t copyMax = psramFound() ? CLOUD_MAX_JPEG : 60 * 1024;
  uint32_t lastHello = 0, lastFail = 0, fails = 0;
  Serial.println("Cloud: " + base + vestQ);
  for (;;) {
    uint32_t t0 = millis();
    if (WiFi.status() != WL_CONNECTED) { http.end(); delay(1000); continue; }
    if (t0 - lastHello >= CLOUD_HELLO_MS || lastHello == 0) {
      lastHello = t0;
      if (http.begin(client, base + vestQ)) {
        http.addHeader("Content-Type", "application/json");
        int code = http.POST(helloJson());
        if (code > 0) http.getString();
        else http.end();
      }
    }
    if (cameraOk && copy) {
      size_t len = 0;
      camera_fb_t *fb = esp_camera_fb_get();
      if (fb) {                              // copy and give the buffer back at once: the stream keeps running
        if (fb->len <= copyMax) { memcpy(copy, fb->buf, fb->len); len = fb->len; }
        esp_camera_fb_return(fb);
      }
      if (len) {
        String url = base + vestQ + "&fps=" + String(fps, 1) + "&rssi=" + String(WiFi.RSSI()) +
                     "&sensor=" + sensorName + "&errors=" + String(errorCount);
        int code = -1;
        if (http.begin(client, url)) {
          http.addHeader("Content-Type", "image/jpeg");
          code = http.POST(copy, len);
          if (code > 0) http.getString();     // read the answer so the connection can be used again
        }
        if (code >= 200 && code < 300) {
          cloudOkMs = millis();
          cloudFrames++;
          fails = 0;
        } else {
          http.end();                         // drop the connection; the next frame opens a new one
          fails++;
          if (millis() - lastFail > 30000) {
            lastFail = millis();
            reportError("cloud upload failed (" + (code < 0 ? HTTPClient::errorToString(code) : "HTTP " + String(code)) +
                        "): check the cloud address (setup page) and the internet on this Wi-Fi");
          }
          delay(min<uint32_t>(fails * 1000, 10000));
        }
      }
    }
    uint32_t used = millis() - t0;
    if (used < CLOUD_FRAME_MS) delay(CLOUD_FRAME_MS - used);
  }
}

// ---------------------------------------------------------------- settings (flash) and USB serial commands
void loadConfig() {
  Preferences p;
  p.begin("vv", true);
  cfgSsid = p.getString("ssid", WIFI_SSID);
  cfgPass = p.getString("pass", WIFI_PASSWORD);
  cfgCloud = p.getString("cloud", CLOUD_URL);
  cfgVest = p.getString("vest", VEST_ID);
  p.end();
  while (cfgCloud.endsWith("/")) cfgCloud.remove(cfgCloud.length() - 1);
}

String jsonEsc(const String &v) {
  String o;
  for (size_t i = 0; i < v.length(); i++) {
    char c = v[i];
    if (c == '"' || c == '\\') { o += '\\'; o += c; }
    else if ((uint8_t)c >= 0x20) o += c;
  }
  return o;
}

// The value of "key" in a flat JSON object of strings (handles \" and \\). found=false when missing.
String jsonGet(const String &j, const char *key, bool &found) {
  String k = String("\"") + key + "\"";
  int i = j.indexOf(k);
  found = false;
  if (i < 0) return "";
  i = j.indexOf(':', i + k.length());
  if (i < 0) return "";
  i = j.indexOf('"', i);
  if (i < 0) return "";
  String out;
  for (int n = i + 1; n < (int)j.length(); n++) {
    char c = j[n];
    if (c == '\\' && n + 1 < (int)j.length()) { out += j[++n]; continue; }
    if (c == '"') { found = true; return out; }
    out += c;
  }
  return "";
}

void printInfo() {
  Serial.println(String("VV-INFO {\"fw\":\"") + FW_VERSION + "\",\"ssid\":\"" + jsonEsc(cfgSsid) +
                 "\",\"cloud\":\"" + jsonEsc(cfgCloud) + "\",\"vest\":\"" + jsonEsc(cfgVest) +
                 "\",\"wifi\":" + (WiFi.status() == WL_CONNECTED ? "true" : "false") + ",\"ip\":\"" +
                 WiFi.localIP().toString() + "\",\"camera\":" + (cameraOk ? "true" : "false") + ",\"camera_starting\":" +
                 (cameraStarting ? "true" : "false") + ",\"sensor\":\"" +
                 sensorName + "\",\"cloud_ok\":" + (cloudOnline() ? "true" : "false") + ",\"cloud_frames\":" +
                 String(cloudFrames) + "}");
}

void pollSerial() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') { if (line.length() < 600) line += c; continue; }
    line.trim();
    if (line == "VV-INFO") printInfo();
    else if (line.startsWith("VV-CONFIG ")) {
      String j = line.substring(10);
      bool fs, fp, fc, fv;
      String ssid = jsonGet(j, "ssid", fs), pass = jsonGet(j, "pass", fp);
      String cloud = jsonGet(j, "cloud", fc), vest = jsonGet(j, "vest", fv);
      if (!fs || ssid.length() == 0 || ssid.length() > 32 || pass.length() > 64) {
        Serial.println("VV-ERROR need ssid (1-32 characters) and pass (0-64)");
      } else {
        Preferences p;
        p.begin("vv", false);
        p.putString("ssid", ssid);
        p.putString("pass", pass);
        if (fc) p.putString("cloud", cloud);
        if (fv && vest.length()) p.putString("vest", vest);
        p.end();
        Serial.println("VV-OK saved, restarting");
        Serial.flush();
        delay(300);
        ESP.restart();
      }
    }
    line = "";
  }
}

// USB serial commands are read by their own task from the first second on, so the setup page can always
// send the Wi-Fi settings, also while the camera sensor or the Wi-Fi is still starting (or stuck).
void serialTask(void *) {
  for (;;) { pollSerial(); vTaskDelay(pdMS_TO_TICKS(20)); }
}

// The camera sensor starts in the background: a missing or loose ribbon cable must not hold up the
// Wi-Fi, the settings or the cloud link.
void cameraTask(void *) {
  Serial.println("Camera: starting the sensor ...");
  bool ok = startCamera();
  cameraOk = ok;
  cameraStarting = false;
  if (ok) Serial.println("Camera: ready");
  else reportError("camera not working: video is off, the rest keeps running");
  vTaskDelete(nullptr);
}

// ---------------------------------------------------------------- Wi-Fi
void connectWiFi() {
  if (cfgSsid.length() == 0) {
    Serial.println("VV-NEEDS-CONFIG no Wi-Fi set: open the setup page (vision-vest.vercel.app/setup.html)");
    return;
  }
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(HOSTNAME);
  WiFi.setSleep(false);                 // no modem sleep: smooth video
  WiFi.setAutoReconnect(true);
  WiFi.begin(cfgSsid.c_str(), cfgPass.c_str());
  WiFi.setTxPower(WIFI_TX_POWER);
  Serial.printf("Wi-Fi: connecting to %s", cfgSsid.c_str());
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) {
    led(0, 0, (millis() / 250) % 2 ? LED_BRIGHTNESS : 0);   // blue blink = connecting
    delay(250);                          // (serialTask keeps reading the setup page's commands meanwhile)
    Serial.print(".");
  }
  Serial.println();
}

// ---------------------------------------------------------------- main
void setup() {
  errLock = xSemaphoreCreateMutex();
  Serial.begin(115200);
  delay(300);
  Serial.println("\nVision Vest camera starting, firmware " FW_VERSION);
  loadConfig();
  Serial.printf("Flash %u MB, PSRAM %u KB\n", ESP.getFlashChipSize() / 1048576, ESP.getPsramSize() / 1024);
  xTaskCreatePinnedToCore(serialTask, "serial", 4096, nullptr, 2, nullptr, 1);
  Serial.println("Ready for settings from the setup page (VV-CONFIG)");
  led(LED_BRIGHTNESS, LED_BRIGHTNESS, 0);
  xTaskCreatePinnedToCore(cameraTask, "camera", 8192, nullptr, 1, nullptr, 1);
  connectWiFi();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("Wi-Fi connected. Stream: http://" + WiFi.localIP().toString() + "/stream");
    Serial.println("VV-WIFI-OK " + WiFi.localIP().toString());
    if (MDNS.begin(HOSTNAME)) MDNS.addService("http", "tcp", 80);
    udp.begin(LAPTOP_PORT + 2);
  } else if (cfgSsid.length()) {
    Serial.println("Wi-Fi not connected yet (wrong name/password, or the network is 5 GHz only). Retrying.");
  }
  startServer();
  if (cfgCloud.length() > 0 && cfgSsid.length() > 0) {
    xTaskCreatePinnedToCore(cloudTask, "cloud", 12288, nullptr, 1, nullptr, 0);
  } else if (cfgSsid.length() > 0) {
    Serial.println("Cloud dashboard off (no cloud address set)");
  }
  printInfo();
}

void loop() {
  static uint32_t lastAnnounce = 0, lastFps = 0, lastFrames = 0, lastWifiMsg = 0;
  static bool wasConnected = false;
  uint32_t now = millis();
  bool up = WiFi.status() == WL_CONNECTED;

  if (up && !wasConnected) {
    Serial.println("Wi-Fi up: http://" + WiFi.localIP().toString() + "/stream");
    Serial.println("VV-WIFI-OK " + WiFi.localIP().toString());
    MDNS.end();
    MDNS.begin(HOSTNAME);
    udp.begin(LAPTOP_PORT + 2);
    lastAnnounce = 0;
  }
  if (!up && wasConnected) Serial.println("Wi-Fi lost, reconnecting");
  if (!up && cfgSsid.length() && now - lastWifiMsg > 10000) {
    lastWifiMsg = now;
    WiFi.reconnect();
  }
  wasConnected = up;

  if (now - lastFps >= 2000) {
    fps = (frames - lastFrames) * 1000.0 / (now - lastFps);
    lastFrames = frames;
    lastFps = now;
  }
  if (up && now - lastAnnounce >= ANNOUNCE_MS) {
    lastAnnounce = now;
    announce();
    if (!cameraOk && !cameraStarting) reportError("camera not working");
  }

  // LED: red = camera fault, purple blink = no Wi-Fi settings yet, blue blink = no Wi-Fi,
  //      green = streaming (laptop or cloud), dim green blink = waiting
  if (cameraStarting) led(LED_BRIGHTNESS, LED_BRIGHTNESS / 2, 0);   // yellow: the sensor is still starting
  else if (!cameraOk) led(LED_BRIGHTNESS, 0, 0);
  else if (!cfgSsid.length()) led((now / 500) % 2 ? LED_BRIGHTNESS : 0, 0, (now / 500) % 2 ? LED_BRIGHTNESS : 0);
  else if (!up) led(0, 0, (now / 250) % 2 ? LED_BRIGHTNESS : 0);
  else if (streaming || cloudOnline()) led(0, LED_BRIGHTNESS, 0);
  else led(0, (now / 1000) % 2 ? LED_BRIGHTNESS : 0, 0);
  delay(50);
}
