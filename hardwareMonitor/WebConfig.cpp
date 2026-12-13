#include "WebConfig.h"
#include "AiMonitor.h"
#include "Brightness.h"
#include <time.h>
#include "DisplayDashboard.h"
#include "Metrics.h"
#include "Panel.h"

#include <Arduino.h>
#include <Preferences.h>
#include <SPIFFS.h>
#include <WebServer.h>
#include <WiFi.h>

static constexpr const char *CONFIG_NAMESPACE = "monitor";
static constexpr const char *AP_SSID = "ESP32-Monitor";
static constexpr const char *DEFAULT_WIFI_SSID = "LanaoTech";
static constexpr const char *DEFAULT_WIFI_PASSWORD = "lanao2025";
static constexpr unsigned long WIFI_CONNECT_TIMEOUT = 15000;

static WebServer server(80);
static Preferences preferences;
// Mode changes last until the next boot. Only Wi-Fi settings persist.
static DisplayMode currentMode = DISPLAY_MODE_TREND;
static bool preferencesReady = false;
static bool apStarted = false;
static BrightnessSchedule brightness;
static uint32_t clockStarted;

static bool connectWiFi();
static void startSetupAccessPoint();
static void setupRoutes();
static void handleRoot();
static void handleMode();
static void handleBrightness();
static void handlePreview();
static void handleWiFi();
static void handleStatus();
static void sendRedirect();
static String htmlPage();
static const char *modeToString(DisplayMode mode);
static DisplayMode parseMode(const String &value);

bool beginWebConfig()
{
  Serial.println("web config starting");
  if (!SPIFFS.begin(true))
  {
    Serial.println("spiffs mount failed");
  }

  preferencesReady = preferences.begin(CONFIG_NAMESPACE, false);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);

  if (!connectWiFi())
  {
    startSetupAccessPoint();
  }

  configTime(0, 0, "ntp.aliyun.com", "ntp.tencent.com", "pool.ntp.org");
  clockStarted = millis();
  setupRoutes();
  server.begin();
  return true;
}

void handleWebConfig()
{
  server.handleClient();
}

DisplayMode getDisplayMode()
{
  return currentMode;
}

static int effectiveBrightness(time_t utc)
{
  // Avoid a flash of full brightness while the first time sample is in flight.
  if (!BrightnessSchedule::valid(utc) && !brightness.isTemporary() &&
      millis() - clockStarted < 10000) return BrightnessSchedule::night;
  return brightness.level(utc);
}

int getBrightness()
{
  return effectiveBrightness(time(nullptr));
}

static bool connectWiFi()
{
  String ssid = DEFAULT_WIFI_SSID;
  String password = DEFAULT_WIFI_PASSWORD;

  if (preferencesReady)
  {
    ssid = preferences.getString("ssid", DEFAULT_WIFI_SSID);
    password = preferences.getString("pass", DEFAULT_WIFI_PASSWORD);
  }

  Serial.print("connecting wifi ssid=");
  Serial.println(ssid);
  WiFi.begin(ssid.c_str(), password.c_str());

  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < WIFI_CONNECT_TIMEOUT)
  {
    delay(250);
    Serial.print(".");
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED)
  {
    Serial.print("station ip=");
    Serial.println(WiFi.localIP());
    return true;
  }

  Serial.println("wifi connect failed");
  return false;
}

static void startSetupAccessPoint()
{
  WiFi.mode(WIFI_AP_STA);

  IPAddress localIp(192, 168, 4, 1);
  IPAddress gateway(192, 168, 4, 1);
  IPAddress subnet(255, 255, 255, 0);
  WiFi.softAPConfig(localIp, gateway, subnet);

  if (WiFi.softAP(AP_SSID, nullptr, 1, false, 4))
  {
    apStarted = true;
    Serial.print("setup ap ssid=");
    Serial.println(AP_SSID);
    Serial.print("setup ap ip=");
    Serial.println(WiFi.softAPIP());
  }
  else
  {
    Serial.println("setup ap failed");
  }
}

static void setupRoutes()
{
  server.on("/", HTTP_GET, handleRoot);
  server.on("/mode", HTTP_POST, handleMode);
  server.on("/brightness", HTTP_POST, handleBrightness);
  server.on("/preview", HTTP_GET, handlePreview);
  server.on("/wifi", HTTP_POST, handleWiFi);
  server.on("/status", HTTP_GET, handleStatus);
}

static void handleRoot()
{
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "text/html; charset=utf-8", htmlPage());
}

static void handleMode()
{
  const String mode = server.arg("mode");
  const DisplayMode selected = parseMode(mode);
  if (mode != modeToString(selected))
  {
    server.send(400, "text/plain", "Invalid mode");
    return;
  }
  currentMode = selected;
  if (server.hasArg("async")) handleStatus();
  else sendRedirect();
}

static void handleBrightness()
{
  String value = server.arg("value");
  if (value == "auto")
  {
    brightness.resume();
    handleStatus();
    return;
  }
  const int level = value.toInt();
  if (value != String(level) || level < BrightnessSchedule::night || level > BrightnessSchedule::day)
  {
    server.send(400, "text/plain", "Invalid brightness");
    return;
  }
  brightness.setTemporary(level, time(nullptr));
  handleStatus();
}

// Leave gaps between batches for serial input and physical display updates.
static constexpr int previewBatchSize = 12;
static constexpr int previewBatches = panel::idleFrames / previewBatchSize;
static_assert(panel::idleFrames % previewBatchSize == 0, "Incomplete preview batch");

static void handlePreview()
{
  // Never copy the live framebuffer to the LAN. Draw isolated demonstration data.
  const String name = server.arg("mode");
  const bool idle = name == "ai-idle";
  const int frames = idle ? previewBatchSize : 1;
  const int part = idle ? server.arg("part").toInt() : 0;
  if (idle && (part < 0 || part >= previewBatches || String(part) != server.arg("part")))
  {
    server.send(400, "text/plain", "Invalid preview part");
    return;
  }
  const DisplayMode mode = parseMode(name);
  const uint32_t now = millis();
  const FeedState state = feedState(currentMode, aiOnline(now), hardwareOnline(now));
  const int minute = BrightnessSchedule::localMinute(time(nullptr));
  static uint8_t pixels[panel::bytes];
  server.sendHeader("Cache-Control", "no-store");
  server.setContentLength(frames * 3 * panel::bytes);
  server.send(200, "application/octet-stream", "");
  for (int f = 0; f < frames; ++f)
  {
    for (int i = 0; i < 3; i++)
    {
      panel::Screen screen(pixels);
      if (idle) screen.ai(i, AiReading{}, part * frames + f);
      else if (name == "standby")
        screen.landscape(i, 0, minute, state == FeedState::Live ? FeedState::PcOffline : state);
      else screen.example(mode, i);
      server.sendContent(reinterpret_cast<const char *>(pixels), sizeof(pixels));
    }
  }
}

static void handleWiFi()
{
  if (preferencesReady && server.hasArg("ssid"))
  {
    preferences.putString("ssid", server.arg("ssid"));
    preferences.putString("pass", server.arg("pass"));
    if (connectWiFi() && apStarted)
    {
      WiFi.softAPdisconnect(true);
      apStarted = false;
    }
  }

  sendRedirect();
}

static void handleStatus()
{
  File index = SPIFFS.open("/index.html", "r");
  bool indexExists = (bool)index;
  size_t indexSize = indexExists ? index.size() : 0;
  if (index)
  {
    index.close();
  }

  String json = "{";
  json += "\"mode\":\"";
  json += modeToString(currentMode);
  json += "\",\"ap_ip\":\"";
  json += apStarted ? WiFi.softAPIP().toString() : "";
  json += "\",\"sta_ip\":\"";
  json += WiFi.localIP().toString();
  json += "\",\"wifi_connected\":";
  json += WiFi.status() == WL_CONNECTED ? "true" : "false";
  const uint32_t tick = millis();
  const bool ai = aiOnline(tick), hardware = hardwareOnline(tick);
  const FeedState state = feedState(currentMode, ai, hardware);
  json += ",\"ai_online\":";
  json += ai ? "true" : "false";
  json += ",\"ai_frames\":";
  json += String(aiFrames());
  json += ",\"ai_display_mask\":";
  json += String(aiDisplayMask());
  json += ",\"display_mask\":";
  json += String(oledDisplayMask());
  json += ",\"cpu_temp_state\":\"";
  json += temperatures[0].status(hardware);
  json += "\",\"gpu_temp_state\":\"";
  json += temperatures[1].status(hardware);
  json += "\"";
  json += ",\"hardware_online\":";
  json += hardware ? "true" : "false";
  json += ",\"standby_reason\":\"";
  if (state == FeedState::PcOffline) json += "pc";
  if (state == FeedState::AiOffline) json += "ai";
  if (state == FeedState::HardwareOffline) json += "hardware";
  json += "\"";
  const time_t now = time(nullptr);
  json += ",\"brightness\":";
  json += String(effectiveBrightness(now));
  json += ",\"brightness_auto\":";
  json += brightness.isTemporary() ? "false" : "true";
  json += ",\"local_minute\":";
  json += String(BrightnessSchedule::localMinute(now));
  json += ",\"index_exists\":";
  json += indexExists ? "true" : "false";
  json += ",\"index_size\":";
  json += indexSize;
  json += "}";

  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", json);
}

static void sendRedirect()
{
  server.sendHeader("Location", "/", true);
  server.send(303, "text/plain", "");
}

static String htmlPage()
{
  String staIp = WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString() : "not connected";
  String apIp = apStarted ? WiFi.softAPIP().toString() : "off";
  String mode = modeToString(currentMode);

  File file = SPIFFS.open("/index.html", "r");
  if (!file)
  {
    return "<!doctype html><meta charset=\"utf-8\"><h1>Missing /index.html</h1><p>Upload hardwareMonitor/data to SPIFFS.</p>";
  }

  if (file.size() == 0)
  {
    file.close();
    return "<!doctype html><meta charset=\"utf-8\"><h1>Empty /index.html</h1><p>Run scripts/upload-data.ps1 to upload hardwareMonitor/data.</p>";
  }

  String page = file.readString();
  file.close();

  page.replace("{{MODE}}", mode);
  page.replace("{{BRIGHTNESS}}", String(getBrightness()));
  page.replace("{{IDLE_BATCHES}}", String(previewBatches));
  page.replace("{{IDLE_BATCH_SIZE}}", String(previewBatchSize));
  page.replace("{{AI_FRAME_MS}}", String(panel::aiFrameMs));
  page.replace("{{AP_IP}}", apIp);
  page.replace("{{STA_IP}}", staIp);
  return page;
}

static const char *modeToString(DisplayMode mode)
{
  if (mode == DISPLAY_MODE_TREND) return "trend";
  if (mode == DISPLAY_MODE_AI) return "ai";
  return mode == DISPLAY_MODE_SPLIT ? "split" : "dashboard";
}

static DisplayMode parseMode(const String &value)
{
  if (value == "trend") return DISPLAY_MODE_TREND;
  if (value == "ai") return DISPLAY_MODE_AI;
  return value == "split" ? DISPLAY_MODE_SPLIT : DISPLAY_MODE_DASHBOARD;
}
