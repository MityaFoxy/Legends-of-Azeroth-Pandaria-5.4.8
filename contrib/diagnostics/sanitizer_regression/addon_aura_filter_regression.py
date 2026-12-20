#!/usr/bin/env python3
"""Exercise both production aura-filter loops, including reload and large lists."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / 'src/server/game/Globals/ObjectMgr.cpp').read_text()
blocks = re.findall(r'Tokenizer tokens\(fields\[(?:12|13)\].*?(?=\n        if \(creatureAddon.mount\))', source, re.S)
assert len(blocks) == 2
prefix = r'''
#include <cassert>
#include <cstdlib>
#include <cstdint>
#include <vector>
using uint32 = uint32_t;
using uint8 = uint8_t;
#define TC_LOG_ERROR(...) ((void)0)
constexpr int SPELL_AURA_CONTROL_VEHICLE=1;
struct SpellInfo { uint32 Id; bool HasAura(int) const { return false; } } valid{7}, rejected{8};
struct Manager { SpellInfo* GetSpellInfo(uint32 id) { return id==7 ? &valid : id==8 ? &rejected : nullptr; } } manager;
auto sSpellMgr=&manager;
bool CheckCreatureAddonSpell(uint32, SpellInfo const* info) { return info->Id!=8; }
struct Addon { std::vector<uint32> auras; };
struct Data { uint32 id=1; } data;
auto creData=&data;
uint32 entry=1,guid=1;
using Tokenizer=std::vector<char const*>;
'''
functions = []
for index, block in enumerate(blocks):
    block = re.sub(r'Tokenizer tokens\(fields\[\d+\].*?;', '', block, count=1)
    functions.append(f'void load{index}(Addon& creatureAddon, Tokenizer const& tokens) {{\n{block}\n}}')
main = r'''
int main() {
  for (auto load : {load0, load1}) {
    Addon addon{{99}};
    load(addon, {"7","421177","8","421175","7"});
    assert((addon.auras==std::vector<uint32>{7,7}));
    load(addon, {"421177","421175"}); assert(addon.auras.empty());
    load(addon, Tokenizer(300,"7")); assert(addon.auras.size()==300);
    for (auto id:addon.auras) assert(id==7);
    load(addon, {}); assert(addon.auras.empty());
  }
}
'''
with tempfile.TemporaryDirectory(prefix='loa-addon-filter-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(prefix + '\n'.join(functions) + main)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print('Both addon loaders: invalid, rejected, mixed, reload and 300-entry cases PASS')
