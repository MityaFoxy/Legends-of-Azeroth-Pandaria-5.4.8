#!/usr/bin/env python3
"""Test the actual Soul Harvest update body with independent aura instances."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
source = (root / 'src/server/scripts/Spells/spell_warlock.cpp').read_text()
script = source.split('class spell_warl_soul_harverst_AuraScript', 1)[1].split('// 1454 - Life Tap', 1)[0]
body = script.split('void OnUpdate(uint32 diff, AuraEffect* /*aurEff*/)', 1)[1].split('void Register()', 1)[0]
assert 'uint32 update = 0;' in script
code = r'''
#include <algorithm>
#include <cassert>
#include <limits>
using uint32 = unsigned;
using uint64 = unsigned long long;
constexpr uint32 IN_MILLISECONDS = 1000;
struct Player;
struct Battleground { bool rated=false; bool IsRatedBG() const { return rated; } };
struct Unit {
    bool alive=true, combat=false; uint32 health=50, max=100; Player* owner=nullptr;
    Player* GetCharmerOrOwnerPlayerOrPlayerItself() { return owner; }
    bool IsAlive() const { return alive; } bool IsInCombat() const { return combat; }
    uint32 GetHealth() const { return health; } uint32 GetMaxHealth() const { return max; } uint32 CountPctFromMaxHealth(uint32 pct) const { return static_cast<uint32>((static_cast<unsigned long long>(max)*pct)/100); }
    void SetHealth(uint32 value) { health=std::min(value,max); }
};
struct Player : Unit {
    bool arena=false; Unit* pet=nullptr; Battleground* bg=nullptr;
    Player() { owner=this; }
    bool InArena() const { return arena; } Battleground* GetBattlegorund() const { return bg; }
    Unit* GetPet() const { return pet; }
};
struct AuraEffect {};
struct Aura {
    uint32 update=0; Unit* holder; Unit* GetUnitOwner() { return holder; }
    void OnUpdate(uint32 diff, AuraEffect* = nullptr) BODY
};
int main() {
    Player owner; Unit pet; pet.owner=&owner; owner.pet=&pet;
    Aura a{0,&owner}, b{0,&pet}; a.OnUpdate(999); assert(owner.health==50 && pet.health==50);
    a.OnUpdate(1); assert(owner.health==52 && pet.health==52);
    b.OnUpdate(1000); assert(owner.health==52 && pet.health==52); // An extra pet aura must not double-heal.
    pet.combat=true; a.OnUpdate(1000); assert(owner.health==54 && pet.health==52); pet.combat=false;
    owner.combat=true; a.OnUpdate(1000); assert(owner.health==54 && pet.health==52); owner.combat=false;
    owner.arena=true; a.OnUpdate(1000); assert(owner.health==54 && pet.health==52); owner.arena=false;
    Battleground bg; bg.rated=true; owner.bg=&bg; a.OnUpdate(1000); assert(owner.health==54 && pet.health==52);
    bg.rated=false; a.OnUpdate(1000); assert(owner.health==56 && pet.health==54);
    owner.alive=false; a.OnUpdate(1000); assert(pet.health==54); owner.alive=true;
    Unit outsider; outsider.owner=&owner; Aura c{0,&outsider}; c.OnUpdate(1000); assert(outsider.health==50);
    pet.alive=false; a.OnUpdate(1000); assert(pet.health==54); pet.alive=true;
    owner.pet=nullptr; owner.health=99; a.OnUpdate(5000); assert(owner.health==100); a.OnUpdate(999); assert(owner.health==100);
    owner.max=0xffffffffu; owner.health=0xfffffffeu; a.OnUpdate(1); assert(owner.health==owner.max);
    Player second; Aura old{0,&second}; old.OnUpdate(500); assert(second.health==50);
    Aura reapplied{0,&second}; reapplied.OnUpdate(500); assert(second.health==50);
    reapplied.OnUpdate(500); assert(second.health==52); // A fresh aura starts its own timer.
    Aura empty{0,nullptr}; empty.OnUpdate(1000);

    Player warlock; Unit demon; demon.owner = &warlock; warlock.pet = &demon;
    Aura ticking{0, &warlock};
    for (unsigned frame = 0; frame < 50; ++frame)
        ticking.OnUpdate(120);
    assert(warlock.health == 62 && demon.health == 62); // Six elapsed seconds.

    ticking.OnUpdate(5300);
    assert(warlock.health == 64 && demon.health == 64); // One heal after a stall.
    ticking.OnUpdate(699);
    assert(warlock.health == 64 && demon.health == 64);
    ticking.OnUpdate(1);
    assert(warlock.health == 66 && demon.health == 66);

    ticking.OnUpdate(705);
    ticking.OnUpdate(std::numeric_limits<uint32>::max());
    assert(warlock.health == 68 && demon.health == 68);
}
'''.replace('BODY', body)
with tempfile.TemporaryDirectory(prefix='soul-harvest-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
