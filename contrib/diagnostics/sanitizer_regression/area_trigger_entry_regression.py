#!/usr/bin/env python3
"""Exercise spherical trigger boundaries and entry/exit gates."""
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(sys.argv[1])
player=(root/'src/server/game/Entities/Player/Player.cpp').read_text()
body=player.split('bool Player::IsInAreaTrigger(const AreaTriggerEntry *areaTrigger) const',1)[1].split('void Player::SetGameMaster(',1)[0]
handler=(root/'src/server/game/Handlers/MiscHandler.cpp').read_text().split('void WorldSession::HandleAreaTriggerOpcode(',1)[1]
gate=handler.split('if (player->GetMapId() != atEntry->ContinentID',1)[1].split('if (player->isDebugAreaTriggers)',1)[0]
assert '(entered && !player->IsInAreaTrigger(atEntry))' in gate
assert handler.index('if (!entered)\n        return;') < handler.index('sObjectMgr->GetAreaTrigger(areaTriggerId)')
assert handler.index('if (player->IsAlive() && entered)') < handler.index('if (!entered)\n        return;')
code=r'''
#include <algorithm>
#include <cassert>
#include <cmath>
struct Position { float x,y,z; Position(float a,float b,float c,float):x(a),y(b),z(c) {} float GetPositionX() const{return x;} float GetPositionY() const{return y;} float GetPositionZ() const{return z;} };
struct AreaTriggerEntry { int ContinentID=0,ShapeType=0; struct { float X=0,Y=0,Z=0; } Pos; float BoxYaw=0,Radius=9,BoxLength=2,BoxWidth=2,BoxHeight=2; };
struct Player { float x=0,y=0,z=0,size=1.5; int map=0;
 int GetMapId() const{return map;} float GetDistance(float a,float b,float c) const {return std::max(0.f,std::sqrt((x-a)*(x-a)+(y-b)*(y-b)+(z-c)*(z-c))-size);}
 bool IsWithinBox(Position const&,float,float,float)const{return true;} bool IsWithinVerticalCylinder(Position const&,float,float)const{return true;}
 bool IsInAreaTrigger(const AreaTriggerEntry* areaTrigger) const BODY
};
bool accepted(Player* player,AreaTriggerEntry* atEntry,bool entered) { return !(player->GetMapId()!=atEntry->ContinentID || (entered && !player->IsInAreaTrigger(atEntry))); }
int main() { AreaTriggerEntry t; Player p; p.z=10.4; assert(accepted(&p,&t,true)); p.z=10.6; assert(!accepted(&p,&t,true)); assert(accepted(&p,&t,false)); p.z=0; assert(accepted(&p,&t,false)); p.map=1; assert(!accepted(&p,&t,false)); assert(!accepted(&p,&t,true)); p.map=0; t.ShapeType=1; assert(p.IsInAreaTrigger(&t)); }
'''.replace('BODY',body)
with tempfile.TemporaryDirectory(prefix='area-trigger-') as directory:
    cpp=Path(directory)/'test.cpp'; binary=Path(directory)/'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2],'-std=c++20','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(cpp),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
