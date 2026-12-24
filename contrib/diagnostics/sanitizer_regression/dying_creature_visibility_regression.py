#!/usr/bin/env python3
"""Guard visibility of a creature during the JUST_DIED aura-removal pass."""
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


unit_h = (root / "src/server/game/Entities/Unit/Unit.h").read_text()
unit_cpp = (root / "src/server/game/Entities/Unit/Unit.cpp").read_text()
creature_cpp = (root / "src/server/game/Entities/Creature/Creature.cpp").read_text()

is_alive = method(unit_h, "bool IsAlive() const")
is_dying = method(unit_h, "bool isDying() const")
invisible_due_to_despawn = method(creature_cpp, "bool Creature::IsInvisibleDueToDespawn() const")

enum_start = unit_h.index("enum DeathState")
death_state = unit_h[enum_start:unit_h.index("};", enum_start) + 2]

# The local death-state-before-aura-removal fix must stay in place; because
# Creature::setDeathState only assigns m_corpseRemoveTime after the base call,
# a JUST_DIED creature still has the old/zero corpse timer during that pass.
unit_death_state = method(unit_cpp, "void Unit::setDeathState(DeathState s)")
assert unit_death_state.index("m_deathState = s;") < unit_death_state.index("RemoveAllAurasOnDeath();")
creature_death_state = method(creature_cpp, "void Creature::setDeathState(DeathState s)")
assert creature_death_state.index("Unit::setDeathState(s);") < creature_death_state.index(
    "m_corpseRemoveTime = time(NULL) + m_corpseDelay;")

source = r'''
#include <cassert>
#include <ctime>

''' + death_state + r'''

struct Unit
{
    DeathState m_deathState = ALIVE;
    bool baseInvisible = false;

    ''' + is_alive + "\n" + is_dying + r'''

    virtual bool IsInvisibleDueToDespawn() const { return baseInvisible; }
};

struct Creature : Unit
{
    std::time_t m_corpseRemoveTime = 0;

    bool IsInvisibleDueToDespawn() const;
};

''' + invisible_due_to_despawn + r'''

int main()
{
    Creature creature;
    std::time_t const now = std::time(nullptr);

    // Alive creatures stay visible regardless of any stale corpse timer.
    creature.m_deathState = ALIVE;
    creature.m_corpseRemoveTime = 0;
    assert(!creature.IsInvisibleDueToDespawn());
    creature.m_corpseRemoveTime = now - 60;
    assert(!creature.IsInvisibleDueToDespawn());

    // Unit::setDeathState sets JUST_DIED before RemoveAllAurasOnDeath(), while
    // Creature::setDeathState sets the new corpse timer only after that call.
    // Detection-aura removal runs a visibility pass at once, so a dying
    // creature must not look despawned when the timer is still zero or stale.
    creature.m_deathState = JUST_DIED;
    creature.m_corpseRemoveTime = 0;
    assert(!creature.IsInvisibleDueToDespawn());
    creature.m_corpseRemoveTime = now - 60;
    assert(!creature.IsInvisibleDueToDespawn());
    creature.m_corpseRemoveTime = now + 60;
    assert(!creature.IsInvisibleDueToDespawn());

    // The corpse remains visible for its whole decay window and disappears
    // only when the timer expires.
    creature.m_deathState = CORPSE;
    creature.m_corpseRemoveTime = now + 60;
    assert(!creature.IsInvisibleDueToDespawn());
    creature.m_corpseRemoveTime = now;
    assert(creature.IsInvisibleDueToDespawn());
    creature.m_corpseRemoveTime = now - 60;
    assert(creature.IsInvisibleDueToDespawn());

    creature.m_deathState = DEAD;
    creature.m_corpseRemoveTime = now;
    assert(creature.IsInvisibleDueToDespawn());

    // Base visibility veto still wins even for alive/dying creatures.
    creature.m_deathState = ALIVE;
    creature.m_corpseRemoveTime = now + 60;
    creature.baseInvisible = true;
    assert(creature.IsInvisibleDueToDespawn());
    creature.m_deathState = JUST_DIED;
    assert(creature.IsInvisibleDueToDespawn());
}
'''

with tempfile.TemporaryDirectory(prefix="loa-dying-visibility-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: JUST_DIED creature remains visible during aura removal; corpse timer still governs despawn")
