#!/usr/bin/env python3
"""Check Soul Harvest hooks the effect-update path used by permanent auras."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
script = (root / 'src/server/scripts/Spells/spell_warlock.cpp').read_text().split(
    'class spell_warl_soul_harverst_AuraScript', 1)[1].split('// 1454 - Life Tap', 1)[0]
assert 'OnEffectUpdate += AuraEffectUpdateFn(spell_warl_soul_harverst_AuraScript::OnUpdate, EFFECT_0, SPELL_AURA_DUMMY)' in script
assert 'OnAuraUpdate +=' not in script
aura = (root / 'src/server/game/Spells/Auras/SpellAuras.cpp').read_text()
duration = aura.split('void Aura::Update(uint32 diff, Unit* caster)', 1)[1].split('// handle manaPerSecond', 1)[0]
effect = (root / 'src/server/game/Spells/Auras/SpellAuraEffects.cpp').read_text().split(
    'void AuraEffect::Update(uint32 diff, Unit* caster)', 1)[1].split('    if (m_isPeriodic', 1)[0]
# Use the actual core duration and effect-update blocks; model only the registered script callback.
code = r'''
#include <cassert>
using uint32=unsigned; using int32=int;
struct Unit {}; struct AuraEffect;
struct Aura { int32 m_duration=-1; int calls=0;
 void CallScriptAuraUpdateHandlers(uint32) {assert(false && "permanent aura cannot use duration update");}
 void CallScriptEffectUpdateHandlers(uint32, AuraEffect*);
 void Update(uint32 diff, Unit* caster) %DURATION% }
;
struct AuraEffect { Aura* base; int index; Aura* GetBase(){return base;}
 void Update(uint32 diff, Unit* caster) %EFFECT% }
;
void Aura::CallScriptEffectUpdateHandlers(uint32, AuraEffect* effect) { if(effect->index==0) ++calls; }
int main() { Aura aura; Unit unit; AuraEffect zero{&aura,0}, one{&aura,1};
 aura.Update(1000,&unit); zero.Update(1000,&unit); one.Update(1000,&unit);
 assert(aura.m_duration==-1 && aura.calls==1);
}
'''.replace('%DURATION%', duration + '\n}').replace('%EFFECT%', effect + '\n}')
with tempfile.TemporaryDirectory(prefix='soul-harvest-dispatch-') as directory:
    cpp = Path(directory) / 'test.cpp'; binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print('PASS: one effect callback per update reaches the permanent-aura path')
