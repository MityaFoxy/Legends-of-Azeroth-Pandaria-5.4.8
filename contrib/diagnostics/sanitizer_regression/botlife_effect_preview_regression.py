#!/usr/bin/env python3
"""Real native effect arithmetic: preview neither draws RNG nor applies live mods."""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
source = (root / "src/server/game/Spells/SpellInfo.cpp").read_text()
start = source.index("int32 SpellEffectInfo::CalcValue(")
end = source.index("int32 SpellEffectInfo::CalcBaseValue(", start)
body = source[start:end]
mock = r'''
#include <cassert>
#include <cmath>
#include <algorithm>
using uint32=unsigned; using int32=int; using uint8=unsigned char;
constexpr int MAX_CLASSES=12, SPELL_ATTR11_SCALING_FROM_ITEM=1, SPELL_ATTR0_LEVEL_DAMAGE_CALCULATION=2;
constexpr int SPELL_EFFECT_APPLY_AURA=6, SPELL_EFFECT_SCHOOL_DAMAGE=2, SPELL_AURA_PERIODIC_DAMAGE=3;
enum SpellModOp {SPELLMOD_ALL_EFFECTS,SPELLMOD_EFFECT1,SPELLMOD_EFFECT2,SPELLMOD_EFFECT3,SPELLMOD_EFFECT4,SPELLMOD_EFFECT5};
int randomCalls=0, liveCalls=0;
float frand(float a,float) { ++randomCalls; return a; }
int irand(int a,int) { ++randomCalls; return a; }
struct SpellScalingEntry {
    int ScalingClass=1,CastTimeMax=0,CastTimeMaxLevel=0,CastTimeMin=0,CoefLevelBase=0;
    uint32 ItemLevel=0,MaxLevel=0; float CoefBase=0;
};
struct Points { float RarePropertiesPoints[1]={10}; };
struct Scaling { float value=10; };
struct PointStore { Points point; Points const* LookupEntry(uint32) { return &point; } } sRandomPropertiesPointsStore;
struct ScaleStore { Scaling scale; Scaling const* LookupEntry(uint32) { return &scale; } } sGtSpellScalingStore;
struct SpellInfo {
    uint32 Id=1,MaxLevel=0,BaseLevel=1,Attributes=0,SpellLevel=0;
    SpellScalingEntry scaling; bool scaled=false;
    bool HasAttribute(int) const { return false; }
    bool IsPositiveEffect(uint8) const { return false; }
    SpellScalingEntry const* GetSpellScaling() const { return scaled ? &scaling : nullptr; }
};
struct Item { uint32 GetItemLevel() const { return 1; } };
struct Player {
    float PreviewSpellMod(uint32,SpellModOp,float value) { return value+10; }
    uint8 GetComboPoints() const { return 0; }
};
struct Unit {
    Player* m_movedPlayer=nullptr; Player* owner=nullptr;
    uint32 GetLevel() const { return 20; }
    Player* GetSpellModOwner() const { return owner; }
    float ApplyEffectModifiers(SpellInfo const*,uint8,float value) const { ++liveCalls; return value+20; }
};
struct SpellEffectInfo {
    float RealPointsPerLevel=0,BasePoints=100,PointsPerComboPoint=0,ScalingMultiplier=0;
    float DeltaScalingMultiplier=0,ComboScalingMultiplier=0;
    int DieSides=9,Effect=SPELL_EFFECT_SCHOOL_DAMAGE,ApplyAuraName=0;
    SpellInfo const* _spellInfo=nullptr; uint8 _effIndex=0;
    int32 CalcValue(Unit const*,int32 const*,Unit const*,Item const*) const;
    int32 PreviewValue(Unit const*,Unit const* = nullptr) const;
    int32 CalculateValue(Unit const*,int32 const*,Unit const*,Item const*,bool) const;
};
'''
tests = r'''
int main() {
    SpellInfo spell; SpellEffectInfo effect; effect._spellInfo=&spell;
    Player owner; Unit caster; caster.owner=&owner;
    assert(effect.PreviewValue(&caster)==125);
    assert(randomCalls==0 && liveCalls==0);
    assert(effect.CalcValue(&caster,nullptr,nullptr,nullptr)==121);
    assert(randomCalls==1 && liveCalls==1);
    spell.scaled=true; effect.ScalingMultiplier=4; effect.DeltaScalingMultiplier=.2f;
    assert(effect.PreviewValue(&caster)==60);
    assert(randomCalls==1 && liveCalls==1);
    assert(effect.CalcValue(&caster,nullptr,nullptr,nullptr)==56);
    assert(randomCalls==2 && liveCalls==2);
    effect.ScalingMultiplier=0; effect.DieSides=-3;
    assert(effect.PreviewValue(&caster)==119);
    assert(randomCalls==2 && liveCalls==2);
}
'''
with tempfile.TemporaryDirectory(prefix="loa-effect-preview-") as directory:
    cpp = pathlib.Path(directory) / "test.cpp"
    exe = pathlib.Path(directory) / "test"
    cpp.write_text(mock + body + tests)
    subprocess.run([sys.argv[2], "-std=c++20", "-UNDEBUG", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", str(cpp), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Native deterministic effect preview passed")
