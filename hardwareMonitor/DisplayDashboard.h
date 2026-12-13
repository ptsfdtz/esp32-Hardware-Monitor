#pragma once
#include <stdint.h>

bool beginDisplay();
void drawDashboard();
int aiDisplayMask();
int oledDisplayMask();
bool hardwareOnline(uint32_t now);
void recordHardwareSample(int cpuTemp, int gpuTemp);
