#include "DisplayDashboard.h"
#include "Config.h"
#include "Brightness.h"
#include "Metrics.h"
#include "Panel.h"
#include "WebConfig.h"
#include <Adafruit_SSD1306.h>
#include <Wire.h>
#include <math.h>
#include <time.h>

static Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
static const int channels[] = {OLED_USAGE_CHANNEL, OLED_CPU_TEMP_CHANNEL, OLED_GPU_TEMP_CHANNEL};
static uint8_t sent[3][panel::bytes];
static panel::History history[3];
static int displayMask = 0;
static bool ready = false;
static FeedTimer hardwareFeed;
static int appliedBrightness[3] = {};

int aiDisplayMask()
{
  return getDisplayMode() == DISPLAY_MODE_AI ? displayMask : 0;
}

int oledDisplayMask()
{
  return displayMask;
}

bool hardwareOnline(uint32_t now)
{
  return hardwareFeed.online(now);
}

void recordHardwareSample(int cpuTemp, int gpuTemp)
{
  const uint32_t now = millis();
  const bool resumed = !hardwareOnline(now);
  temperatures[0].record(cpuTemp, now, resumed);
  temperatures[1].record(gpuTemp, now, resumed);
  for (int i = 0; i < 3; ++i)
  {
    if (resumed)
    {
      history[i].count = 0;
      metrics[i].currentValue = metrics[i].targetValue;
    }
    history[i].add(int(metrics[i].targetValue));
  }
  hardwareFeed.received(now);
}

static bool selectChannel(int channel)
{
  Wire.beginTransmission(PCA9848A_ADDR);
  Wire.write(1 << channel);
  return Wire.endTransmission() == 0;
}

bool beginDisplay()
{
  Wire.begin(OLED_SDA, OLED_SCL);
  Wire.setClock(400000);
  for (int channel : channels)
  {
    if (!selectChannel(channel) || !display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR, false, false))
      return false;
    display.clearDisplay();
    display.display();
  }
  ready = true;
  return true;
}

void drawDashboard()
{
  if (!ready) return;
  static uint32_t lastDraw = 0;
  const uint32_t now = millis();
  const DisplayMode mode = getDisplayMode();
  const bool ai = mode == DISPLAY_MODE_AI;
  const FeedState state = feedState(mode, aiOnline(now), hardwareOnline(now));
  const bool online = state == FeedState::Live;
  if (now - lastDraw < (online && !ai ? 42u : 96u)) return;
  lastDraw = now;

  int load[3];
  for (int i = 0; i < 3; ++i) load[i] = int(roundf(metrics[i].currentValue));
  const int brightness = getBrightness();
  const int minute = online ? -1 : BrightnessSchedule::localMinute(time(nullptr));
  for (int i = 0; i < 3; ++i)
  {
    uint8_t *buffer = display.getBuffer();
    panel::Screen screen(buffer);
    if (!online) screen.landscape(i, now/1500, minute, state);
    else if (ai)
    {
      const auto &r = aiReadings[i];
      screen.ai(i, r, now / panel::aiFrameMs);
    }
    else if (mode == DISPLAY_MODE_TREND)
      screen.trend(i,load[i],i < 2 ? temperatures[i].value : -1,history[i],i < 2 && temperatures[i].held);
    else if (mode == DISPLAY_MODE_DASHBOARD && i == 0) screen.usage(load);
    else
    {
      int part = mode == DISPLAY_MODE_SPLIT ? i : i-1;
      screen.large(part, part == 2 ? load[2] : temperatures[part].value, part < 2 && temperatures[part].held);
    }

    // The three displays share one framebuffer and one I2C bus.
    const int bit = 1 << i;
    const bool dirty = !(displayMask & bit) || memcmp(sent[i],buffer,panel::bytes) != 0;
    if (!dirty && appliedBrightness[i] == brightness) continue;
    displayMask &= ~bit;
    if (!selectChannel(channels[i])) continue;
    if (appliedBrightness[i] != brightness)
    {
      display.ssd1306_command(SSD1306_SETCONTRAST);
      display.ssd1306_command(uint8_t(brightness * 255 / 100));
    }
    if (dirty) display.display();
    Wire.beginTransmission(OLED_ADDR);
    if (Wire.endTransmission() == 0)
    {
      displayMask |= bit;
      appliedBrightness[i] = brightness;
      memcpy(sent[i],buffer,panel::bytes);
    }
  }
}
