#!/usr/bin/env python3
"""Compile actual read-only spell modifier projection; preserve live mod state."""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
source = (root / "src/server/game/Entities/Player/Player.cpp").read_text()
start = source.index("float Player::PreviewSpellMod(")
end = source.index("\nvoid Player::ApplyCostSpellMod(", start)
body = source[start:end]
assert "DropModCharge(" not in body
assert "m_spellMods[op].sort" not in body
code = r'''
#include <cassert>
#include <list>
#include <vector>
using uint32=unsigned; using int32=int;
enum SpellModOp { SPELLMOD_COST, SPELLMOD_COST2, SPELLMOD_CASTING_TIME,
    SPELLMOD_COOLDOWN, SPELLMOD_DAMAGE, MAX_SPELLMOD };
enum { SPELLMOD_FLAT, SPELLMOD_PCT };
struct Aura { bool IsUsingCharges() const { return true; } };
struct SpellModifier {
    int type, value; uint32 spellId; int charges=0; Aura* ownerAura=nullptr;
    bool affects=true;
};
using SpellModList=std::list<SpellModifier*>;
struct SpellInfo {};
struct Manager {
    SpellInfo info;
    SpellInfo const* GetSpellInfo(uint32 id) { return id ? &info : nullptr; }
} manager;
auto* sSpellMgr=&manager;
template<class T> void AddPct(T& value, float pct) { value += value*pct/100; }
struct Player {
    SpellModList m_spellMods[MAX_SPELLMOD];
    bool IsAffectedBySpellmod(SpellInfo const*, SpellModifier* mod, void*) { return mod && mod->affects; }
    float PreviewSpellMod(uint32, SpellModOp, float);
};
''' + body + r'''
int main() {
    Player player;
    SpellModifier flat{SPELLMOD_FLAT, 20, 1}, pct{SPELLMOD_PCT, 50, 2};
    player.m_spellMods[SPELLMOD_COST]={&flat,&pct};
    auto before=player.m_spellMods[SPELLMOD_COST];
    assert(player.PreviewSpellMod(1,SPELLMOD_COST,100)==180);
    assert(player.m_spellMods[SPELLMOD_COST]==before);
    assert(player.PreviewSpellMod(0,SPELLMOD_COST,100)==100);
    assert(player.PreviewSpellMod(1,MAX_SPELLMOD,100)==100);
    pct.affects=false;
    assert(player.PreviewSpellMod(1,SPELLMOD_COST,100)==120);
    pct.affects=true;
    Aura charged;
    pct.ownerAura=&charged; pct.charges=1; pct.value=-100;
    assert(player.PreviewSpellMod(1,SPELLMOD_COST,100)==120);
    assert(pct.charges==1);
    pct.value=50;
    assert(player.PreviewSpellMod(1,SPELLMOD_COST,100)==180);
    player.m_spellMods[SPELLMOD_DAMAGE]={&pct};
    assert(player.PreviewSpellMod(1,SPELLMOD_DAMAGE,100)==100);
    pct.value=-50;
    assert(player.PreviewSpellMod(1,SPELLMOD_DAMAGE,100)==50);
    pct.charges=-1;
    assert(player.PreviewSpellMod(1,SPELLMOD_DAMAGE,100)==100);
    assert(player.m_spellMods[SPELLMOD_COST]==before);
    pct.charges=0; pct.ownerAura=nullptr; pct.value=-100;
    player.m_spellMods[SPELLMOD_CASTING_TIME]={&pct};
    assert(player.PreviewSpellMod(1,SPELLMOD_CASTING_TIME,12000)==12000);
    assert(player.PreviewSpellMod(1,SPELLMOD_CASTING_TIME,3000)==0);
}
'''
with tempfile.TemporaryDirectory(prefix="loa-preview-") as directory:
    cpp = pathlib.Path(directory) / "test.cpp"
    exe = pathlib.Path(directory) / "test"
    cpp.write_text(code)
    subprocess.run([sys.argv[2], "-std=c++20", "-UNDEBUG", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", str(cpp), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Read-only native modifier preview passed")
