#!/usr/bin/env python3
"""Guard CombatManager::SetInCombatWith against asymmetric references."""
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


combat_cpp = (root / "src/server/game/Combat/CombatManager.cpp").read_text()
set_combat = method(combat_cpp, "bool CombatManager::SetInCombatWith(Unit* who, bool addSecondUnitSuppressed)")
reverse = "if (other.IsInCombatWith(ownerGuid))"
assert "CombatManager& other = who->GetCombatManager();" in set_combat
assert reverse in set_combat
assert set_combat.index(reverse) < set_combat.index("new PvPCombatReference(")
assert set_combat.index(reverse) < set_combat.index("new CombatReference(")
assert "other.PutReference(ownerGuid, ref);" in set_combat
assert "who->GetCombatManager().PutReference(_owner->GetGUID(), ref);" not in set_combat

source = r'''
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <map>
#include <string>
#include <type_traits>

using uint32 = std::uint32_t;

struct ObjectGuid
{
    uint32 id = 0;
    ObjectGuid() = default;
    explicit ObjectGuid(uint32 value) : id(value) { }
    std::string ToString() const { return std::to_string(id); }
    bool operator<(ObjectGuid const& other) const { return id < other.id; }
    bool operator==(ObjectGuid const& other) const { return id == other.id; }
};

namespace Trinity
{
namespace Containers
{
template <class M>
auto MapGetValuePtr(M& map, typename M::key_type const& key)
{
    auto itr = map.find(key);
    if constexpr (std::is_pointer_v<typename M::mapped_type>)
        return itr != map.end() ? itr->second : nullptr;
    else
        return itr != map.end() ? &itr->second : nullptr;
}
}
}

struct CombatManager;

struct Unit
{
    ObjectGuid guid;
    CombatManager* manager = nullptr;
    bool controlled = false;

    explicit Unit(uint32 id) : guid(id) { }
    ObjectGuid GetGUID() const { return guid; }
    CombatManager& GetCombatManager();
    uint32 GetMapId() const { return 1; }
    uint32 GetInstanceId() const { return 0; }
    bool IsControlledByPlayer() const { return controlled; }
};

struct CombatReference
{
    static inline unsigned created = 0;
    Unit* first;
    Unit* second;
    bool isPvp;

    CombatReference(Unit* a, Unit* b, bool pvp = false) : first(a), second(b), isPvp(pvp) { ++created; }
    virtual ~CombatReference() = default;
    void Refresh() { }
    void Suppress(Unit*) { }
};

struct PvPCombatReference : CombatReference
{
    PvPCombatReference(Unit* a, Unit* b) : CombatReference(a, b, true) { }
    void RefreshTimer() { }
};

struct CombatManager
{
    Unit* _owner = nullptr;
    std::map<ObjectGuid, CombatReference*> _pveRefs;
    std::map<ObjectGuid, PvPCombatReference*> _pvpRefs;

    static bool CanBeginCombat(Unit const* a, Unit const* b) { return a && b && a != b; }
    bool IsInCombatWith(ObjectGuid const& guid) const
    {
        return _pveRefs.find(guid) != _pveRefs.end() || _pvpRefs.find(guid) != _pvpRefs.end();
    }
    bool IsInCombatWith(Unit const* who) const { return IsInCombatWith(who->GetGUID()); }
    void PutReference(ObjectGuid const& guid, CombatReference* ref)
    {
        if (ref->isPvp)
            _pvpRefs[guid] = static_cast<PvPCombatReference*>(ref);
        else
            _pveRefs[guid] = ref;
    }
    bool UpdateOwnerCombatState() const { return false; }
    static void NotifyAICombat(Unit*, Unit*) { }
    bool SetInCombatWith(Unit* who, bool addSecondUnitSuppressed = false);
};

CombatManager& Unit::GetCombatManager() { return *manager; }

#define TC_LOG_ERROR(...) ((void)0)
''' + "\n" + set_combat + r'''

int main()
{
    Unit a(1), b(2);
    CombatManager managerA, managerB;
    a.manager = &managerA;
    b.manager = &managerB;
    managerA._owner = &a;
    managerB._owner = &b;

    // Normal PvE link is installed symmetrically.
    assert(managerA.SetInCombatWith(&b));
    assert(managerA.IsInCombatWith(b.GetGUID()));
    assert(managerB.IsInCombatWith(a.GetGUID()));
    assert(CombatReference::created == 1);
    CombatReference* firstRef = managerA._pveRefs[b.GetGUID()];
    managerA._pveRefs.clear();
    managerB._pveRefs.clear();
    delete firstRef;

    // A pre-existing reverse entry must stop creation of a second reference.
    CombatReference* stale = new CombatReference(&b, &a);
    managerB._pveRefs[a.GetGUID()] = stale;
    unsigned const before = CombatReference::created;
    assert(!managerA.SetInCombatWith(&b));
    assert(CombatReference::created == before);
    assert(!managerA.IsInCombatWith(b.GetGUID()));
    assert(managerB.IsInCombatWith(a.GetGUID()));
    managerB._pveRefs.clear();
    delete stale;

    // PvP references also stay symmetric and do not double-create.
    a.controlled = b.controlled = true;
    assert(managerA.SetInCombatWith(&b));
    assert(managerA.IsInCombatWith(b.GetGUID()));
    assert(managerB.IsInCombatWith(a.GetGUID()));
    assert(CombatReference::created == before + 1);
    CombatReference* pvpRef = managerA._pvpRefs[b.GetGUID()];
    managerA._pvpRefs.clear();
    managerB._pvpRefs.clear();
    delete pvpRef;
}
'''

with tempfile.TemporaryDirectory(prefix="loa-combat-symmetry-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: CombatManager checks reverse references before creating a new link")
