#!/usr/bin/env python3
"""Exercise production item-link suffix selection against MoP's scalar DBC string."""
from pathlib import Path
import subprocess
import sys
import tempfile

source=(Path(sys.argv[1])/'src/server/game/LuaEngine/ItemMethods.cpp').read_text()
if len(sys.argv)>3:
    source=subprocess.check_output(['git','-C',sys.argv[1],'show',sys.argv[3]+':src/server/game/LuaEngine/ItemMethods.cpp'],text=True)
block=source.split('        if (int32 itemRandPropId =',1)[1].split('        std::ostringstream oss;',1)[0]
block='if (int32 itemRandPropId ='+block
code=r'''
#include <cassert>
#include <string>
#include <cstdint>
using int32=int32_t;
constexpr int DEFAULT_LOCALE=0;
struct ItemRandomPropertiesEntry { char const* nameSuffix; };
using ItemRandomSuffixEntry=ItemRandomPropertiesEntry;
struct Store {
  ItemRandomPropertiesEntry entry{"of the Eagle"};
  ItemRandomPropertiesEntry const* LookupEntry(int id) const { return id==7 ? &entry : nullptr; }
} sItemRandomPropertiesStore,sItemRandomSuffixStore;
struct Item { int id; int GetItemRandomPropertyId() const { return id; } };
struct Template { std::string Name1="Vest"; } prototype;
std::string link(int id, int loc_idx) {
  Item value{id}; auto item=&value; auto temp=&prototype; std::string name=temp->Name1;
  BLOCK
  return name;
}
int main() {
  for(int locale=0;locale<9;++locale) {
    assert(link(7,locale)=="Vest of the Eagle");
    assert(link(-7,locale)=="Vest of the Eagle");
    assert(link(0,locale)=="Vest");
    assert(link(123,locale)=="Vest");
  }
  sItemRandomPropertiesStore.entry.nameSuffix=nullptr;
  assert(link(7,8)=="Vest");
  sItemRandomSuffixStore.entry.nameSuffix="";
  assert(link(-7,8)=="Vest");
}
'''.replace('BLOCK',block)
with tempfile.TemporaryDirectory(prefix='loa-item-link-') as tmp:
    cpp=Path(tmp)/'test.cpp';exe=Path(tmp)/'test';cpp.write_text(code)
    subprocess.run([sys.argv[2],'-std=c++20','-fsanitize=address,undefined',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print('Item links: properties, suffixes, missing/empty strings and nine locales PASS')
