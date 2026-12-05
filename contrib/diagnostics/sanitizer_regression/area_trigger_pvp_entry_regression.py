#!/usr/bin/env python3
"""Exercise the actual battleground and OutdoorPvP dispatch after trigger validation."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / 'src/server/game/Handlers/MiscHandler.cpp').read_text()
handler = source.split('void WorldSession::HandleAreaTriggerOpcode(', 1)[1].split(
    'void WorldSession::HandleUpdateAccountData(', 1)[0]
start = handler.index('    // PvP trigger handlers') if '    // PvP trigger handlers' in handler else handler.index('    if (Battleground* bg')
end = handler.index('    AreaTriggerStruct const* at', start)
block = handler[start:end]
code = r'''
#include <cassert>
constexpr int STATUS_IN_PROGRESS = 1;
struct Player;
struct Battleground { int status=STATUS_IN_PROGRESS, calls=0;
 int GetStatus() {return status;} void HandleAreaTrigger(Player*, unsigned, bool) {++calls;} };
struct OutdoorPvP { int calls=0; bool handled=false;
 bool HandleAreaTrigger(Player*, unsigned, bool) {++calls; return handled;} };
struct Player { Battleground* bg=nullptr; OutdoorPvP* pvp=nullptr;
 Battleground* GetBattleground(){return bg;} OutdoorPvP* GetOutdoorPvP(){return pvp;} };
void dispatch(Player* player, bool entered, int& teleportStage) {
 Player* _player=player; unsigned areaTriggerId=1;
 BLOCK
 ++teleportStage;
}
int main() {
 Battleground bg; OutdoorPvP pvp; Player player{&bg,&pvp}; int next=0;
 dispatch(&player,false,next); assert(bg.calls==0 && pvp.calls==0 && next==0);
 dispatch(&player,true,next); assert(bg.calls==1 && pvp.calls==1 && next==1);
 bg.status=0; pvp.handled=true;
 dispatch(&player,true,next); assert(bg.calls==1 && pvp.calls==2 && next==1);
}
'''.replace('BLOCK', block)
with tempfile.TemporaryDirectory(prefix='area-trigger-pvp-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print('PASS: exit cannot invoke PvP actions; valid entry and handled return are preserved')
