#include "../hardwareMonitor/Metrics.h"
#include <cassert>
#include <cstring>

int main()
{
  TemperatureMetric cpu, gpu;
  cpu.record(-1, 100, true);
  assert(cpu.value == -1 && !cpu.held);
  cpu.record(57, 1000, false);
  gpu.record(51, 1000, false);
  cpu.record(-1, 2000, false);
  gpu.record(52, 2000, false);
  assert(cpu.value == 57 && cpu.held && gpu.value == 52 && !gpu.held);
  assert(!strcmp(cpu.status(true), "hold") && !strcmp(gpu.status(true), "ok"));
  assert(!strcmp(gpu.status(false), "missing"));
  cpu.record(-1, 20999, false);
  assert(cpu.held);
  cpu.record(-1, 21000, false);
  assert(cpu.value == -1 && !cpu.held);
  cpu.record(68, 22000, false);
  assert(cpu.value == 68 && !cpu.held);
  cpu.record(-1, 31000, true);
  assert(cpu.value == -1 && !cpu.held);
  gpu.record(50, UINT32_MAX - 999, false);
  gpu.record(-1, 1000, false);
  assert(gpu.held && gpu.value == 50);
  gpu.record(-1, 19000, false);
  assert(gpu.value == -1 && !gpu.held);
}
