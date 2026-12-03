#!/usr/bin/env python3
"""Check the GPS formatting expressions with missing entries and names."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / 'src/server/scripts/Commands/cs_misc.cpp').read_text()
gps = source.split('static bool HandleGPSCommand', 1)[1].split('LiquidData liquidStatus;', 1)[0]
expressions = re.findall(r'\((\w+Entry && \w+Entry->(?:name|area_name) \? \w+Entry->(?:name|area_name) : "<unknown>")\)', gps)
assert len(expressions) == 3
code = r'''
#include <cassert>
#include <string_view>
struct Map { char const* name; };
struct Area { char const* area_name; };
int main() {
  Map map{nullptr}; Area zone{nullptr}, area{nullptr};
  Map* mapEntry = nullptr; Area* zoneEntry = nullptr; Area* areaEntry = nullptr;
  auto check = [&] { assert(std::string_view(MAP)=="<unknown>"); assert(std::string_view(ZONE)=="<unknown>"); assert(std::string_view(AREA)=="<unknown>"); };
  check(); mapEntry=&map; zoneEntry=&zone; areaEntry=&area; check();
  map.name="map"; zone.area_name="zone"; area.area_name="area";
  assert(std::string_view(MAP)=="map"); assert(std::string_view(ZONE)=="zone"); assert(std::string_view(AREA)=="area");
}
'''.replace('MAP',expressions[0]).replace('ZONE',expressions[1]).replace('AREA',expressions[2])
with tempfile.TemporaryDirectory(prefix='gps-names-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
