#!/usr/bin/env python3
"""Exercise saved Explore objective restoration with bounded storage indexes."""
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(sys.argv[1])
source=(root/'src/server/game/Entities/Player/Player.cpp').read_text()
loader=source.split('void Player::_LoadQuestObjectiveStatus(',1)[1].split('void Player::_LoadQuestStatusRewarded(',1)[0]
fragment=loader.split('SetQuestSlotCounter(i, objective.StorageIndex, amount);',1)[1].split('break;',1)[0]
code=r'''
#include <cassert>
using uint32 = unsigned;
enum { QUEST_OBJECTIVE_AREATRIGGER=10, QUEST_OBJECTIVES_COUNT=4 };
struct Objective { int Type, StorageIndex; } objective;
unsigned state=0; void SetQuestSlotState(unsigned, unsigned value) { state |= value; }
void restore(unsigned amount, int type, int index) {
    objective={type,index}; unsigned i=0; FRAGMENT
}
int main() {
    for (int i=0;i<4;++i) { state=0; restore(1,10,i); assert(state==(256u<<i)); }
    state=0; restore(0,10,0); restore(1,1,0); restore(1,10,-1); restore(1,10,4); restore(1,10,32); assert(state==0);
}
'''.replace('FRAGMENT',fragment)
with tempfile.TemporaryDirectory(prefix='quest-explore-') as directory:
    cpp=Path(directory)/'test.cpp'; binary=Path(directory)/'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2],'-std=c++20','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(cpp),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
