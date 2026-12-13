#pragma once
#include <stdint.h>

struct Metric
{
  const char *label;
  float currentValue;
  float targetValue;
  int maxValue;
};

constexpr int UNKNOWN_TEMPERATURE = -1;

struct TemperatureMetric
{
  int value = UNKNOWN_TEMPERATURE;
  bool held = false;
  uint32_t lastValid = 0;

  // A missing probe sample is different from losing the USB connection.
  void record(int reading, uint32_t now, bool reconnected)
  {
    if (reading > 0 && reading < 200)
    {
      value = reading;
      lastValid = now;
      held = false;
      return;
    }
    held = !reconnected && value != UNKNOWN_TEMPERATURE && now - lastValid < 20000u;
    if (!held) value = UNKNOWN_TEMPERATURE;
  }

  const char *status(bool online) const
  {
    if (!online || value == UNKNOWN_TEMPERATURE) return "missing";
    return held ? "hold" : "ok";
  }
};

extern Metric metrics[3];
extern TemperatureMetric temperatures[2];

void updateAnimation(float dt);
