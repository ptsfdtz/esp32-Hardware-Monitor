#include "SerialProtocol.h"
#include "AiMonitor.h"
#include "Brightness.h"
#include "DisplayDashboard.h"

#include "Metrics.h"
#include <Arduino.h>
#include <sys/time.h>

static String inputLine = "";
static bool overflow = false;

static void parseData(const String &data);
static bool getField(const String &data, const String &key, String &value);
static int getNumber(const String &data, const String &key, int maximum);

void readSerialData()
{
  while (Serial.available())
  {
    char c = Serial.read();

    if (c == '\n')
    {
      inputLine.trim();

      if (!overflow && inputLine.length() > 0)
      {
        parseData(inputLine);
      }

      inputLine = "";
      overflow = false;
    }
    else
    {
      if (inputLine.length() >= 192 || c == 0) overflow = true;
      if (!overflow) inputLine += c;
    }
  }
}

// A USB timestamp also allows offline startup, without waiting for NTP.
static void syncClock(const String &data)
{
  String value;
  if (!getField(data, "UTC", value) || value.length() != 10) return;
  int64_t utc = 0;
  for (char c : value)
  {
    if (c < '0' || c > '9') return;
    utc = utc * 10 + (c - '0');
  }
  if (!BrightnessSchedule::valid(utc)) return;
  const int64_t drift = utc - time(nullptr);
  if (drift < -2 || drift > 2)
  {
    timeval tv = {time_t(utc), 0};
    settimeofday(&tv, nullptr);
  }
}

// 接收格式：CPU=45;GPU=52;RAM=68;CPU_TEMP=56;GPU_TEMP=61;UTC=1797091200
static void parseData(const String &data)
{
  if (data.startsWith("AI="))
  {
    parseAiFrame(data.c_str(), millis());
    return;
  }
  if (!data.startsWith("CPU=")) return;
  // A partial or malformed frame must not keep a stale dashboard alive.
  const int cpu = getNumber(data, "CPU", 100);
  const int gpu = getNumber(data, "GPU", 100);
  const int ram = getNumber(data, "RAM", 100);
  if (cpu < 0 || gpu < 0 || ram < 0) return;
  syncClock(data);
  metrics[0].targetValue = cpu;
  metrics[1].targetValue = gpu;
  metrics[2].targetValue = ram;

  recordHardwareSample(getNumber(data, "CPU_TEMP", 199), getNumber(data, "GPU_TEMP", 199));
}

static bool getField(const String &data, const String &key, String &value)
{
  const String target = key + "=";
  int startIndex = data.indexOf(target);

  if (startIndex < 0 || (startIndex > 0 && data[startIndex-1] != ';'))
  {
    return false;
  }

  startIndex += target.length();

  int endIndex = data.indexOf(';', startIndex);
  if (endIndex == -1)
  {
    endIndex = data.length();
  }

  value = data.substring(startIndex, endIndex);
  value.trim();
  return true;
}

static int getNumber(const String &data, const String &key, int maximum)
{
  String digits;
  if (!getField(data, key, digits) || !digits.length()) return UNKNOWN_TEMPERATURE;
  int value = 0;
  for (char c : digits)
  {
    if (c < '0' || c > '9') return UNKNOWN_TEMPERATURE;
    value = value * 10 + (c - '0');
    if (value > maximum) return UNKNOWN_TEMPERATURE;
  }
  return value;
}
