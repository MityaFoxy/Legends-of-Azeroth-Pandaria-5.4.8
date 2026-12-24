#!/usr/bin/env python3
"""Guard Spirit of Redemption hostile-aura cleanup against reapplying loops."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]


def method(text, signature):
    start = text.index(signature)
    end = text.index("{", start) + 1
    depth = 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


priest_cpp = (root / "src/server/scripts/Spells/spell_priest.cpp").read_text()
absorb = method(priest_cpp, "void Absorb(AuraEffect*, DamageInfo& dmgInfo, uint32& absorbAmount)")
assert "itr = auras.begin()" not in absorb
assert "priest->RemoveAura(itr)" not in absorb

guard_start = absorb.index("ObjectGuid const priestGuid = priest->GetGUID();")
guard_end_marker = "} reentryGuard{activeSpiritAbsorbs, priestGuid};"
guard_end = absorb.index(guard_end_marker, guard_start) + len(guard_end_marker)
reentry_guard = absorb[guard_start:guard_end]
assert "static thread_local std::vector<ObjectGuid> activeSpiritAbsorbs;" in reentry_guard
assert "std::find(activeSpiritAbsorbs.begin(), activeSpiritAbsorbs.end(), priestGuid)" in reentry_guard
assert "~AbsorbReentryGuard()" in reentry_guard

block_start = absorb.index("// Collect first, then remove each aura once.")
block_end = absorb.index("priest->CastSpell(priest, SPELL_PRIEST_SPIRIT_OF_REDEMPTION_ROOT", block_start)
cleanup = absorb[block_start:block_end]
assert "std::vector<std::pair<uint32, ObjectGuid>> hostileAuras;" in cleanup
assert "hostileAuras.emplace_back" in cleanup
assert "priest->RemoveAura(aura.first, aura.second);" in cleanup
assert "priest->RemoveAura(itr)" not in absorb

source = r'''
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <functional>
#include <map>
#include <utility>
#include <vector>

using uint32 = std::uint32_t;
using ObjectGuid = std::uint32_t;

struct DamageInfo
{
    uint32 damage = 0;
    uint32 GetDamage() const { return damage; }
};

struct AuraBase
{
    ObjectGuid caster = 0;

    ObjectGuid GetCasterGUID() const { return caster; }
};

struct AuraApplication
{
    bool positive = false;
    AuraBase base;

    bool IsPositive() const { return positive; }
    AuraBase* GetBase() { return &base; }
};

using AppliedAuras = std::map<uint32, AuraApplication*>;

struct Player
{
    ObjectGuid guid = 1;
    AppliedAuras applied;
    unsigned removes = 0;
    std::function<void()> onRemove;

    ObjectGuid GetGUID() const { return guid; }
    AppliedAuras const& GetAppliedAuras() const { return applied; }

    void RemoveAura(uint32 id, ObjectGuid caster)
    {
        auto itr = applied.find(id);
        if (itr == applied.end())
            return;
        delete itr->second;
        applied.erase(itr);
        ++removes;

        // Removing Guards' Mark updates visibility and the alarm bot marks the
        // still-alive priest again immediately; model that reapplication.
        auto* again = new AuraApplication{false, {caster}};
        applied.emplace(id, again);

        // Removal callbacks may re-enter Absorb (including after 20711 itself
        // was removed/re-applied). The reentry guard must stop nested cleanup.
        if (onRemove)
            onRemove();
    }
};
''' + "\nvoid CleanupHostileAuras(Player* priest, DamageInfo& dmgInfo, uint32& absorbAmount)\n{\n" + reentry_guard + "\n" + cleanup + "\n}\n" + r'''
int main()
{
    Player priest;
    DamageInfo damage{75};
    uint32 absorb = 0;
    priest.applied.emplace(1, new AuraApplication{false, {999}});
    priest.applied.emplace(2, new AuraApplication{true, {999}});
    priest.applied.emplace(3, new AuraApplication{false, {priest.guid}});
    priest.applied.emplace(4, new AuraApplication{false, {777}});
    priest.onRemove = [&] {
        uint32 nestedAbsorb = 0;
        CleanupHostileAuras(&priest, damage, nestedAbsorb);
    };

    CleanupHostileAuras(&priest, damage, absorb);
    assert(priest.removes == 2); // each externally sourced hostile aura is attempted once
    assert(priest.applied.count(1) && priest.applied.count(4));
    assert(priest.applied.count(2) && priest.applied.count(3));
    for (auto const& entry : priest.applied)
        delete entry.second;
}
'''

with tempfile.TemporaryDirectory(prefix="loa-spirit-redemption-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: Spirit of Redemption snapshots hostile auras and removes each once")
