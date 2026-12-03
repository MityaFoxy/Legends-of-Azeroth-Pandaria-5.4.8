#!/usr/bin/env python3
"""Exercise the actual SAI condition branch against mismatched runtime AI types."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
source = (root / 'src/server/game/Conditions/ConditionMgr.cpp').read_text()
branch = source.split('case CONDITION_SAI_PHASE:', 1)[1].split('case CONDITION_PLAYER_SPEC:', 1)[0]
program = r'''
#include <cassert>
#include <string>
using uint32 = unsigned;
#define CAST_AI(type, ai) dynamic_cast<type*>(ai)
struct Script { uint32 phase; uint32 GetPhase() { return phase; } };
struct CreatureAI { virtual ~CreatureAI() = default; };
struct SmartAI : CreatureAI { uint32 phase = 3; uint32 GetPhase() { return phase; } };
struct OtherCreatureAI : CreatureAI {};
struct GameObjectAI { virtual ~GameObjectAI() = default; };
struct SmartGameObjectAI : GameObjectAI { Script script{3}; Script* GetScript() { return &script; } };
struct OtherGameObjectAI : GameObjectAI {};
struct Creature { CreatureAI* ai; bool pet = false; std::string GetAIName() { return "SmartAI"; } bool IsPet() { return pet; } CreatureAI* AI() { return ai; } };
struct GameObject { GameObjectAI* ai; std::string GetAIName() { return "SmartAI"; } GameObjectAI* AI() { return ai; } };
struct Object { Creature* creature = nullptr; GameObject* go = nullptr; Creature* ToCreature() { return creature; } GameObject* ToGameObject() { return go; } };
bool evaluate(Object* object, uint32 ConditionValue1) {
    bool condMeets = false;
    switch (1) { case 1: BRANCH default: break; }
    return condMeets;
}
int main() {
    SmartAI smart; OtherCreatureAI other; Creature c{&smart}; Object obj{&c};
    assert(evaluate(&obj, 3)); assert(!evaluate(&obj, 2));
    c.ai = &other; assert(!evaluate(&obj, 3)); c.ai = nullptr; assert(!evaluate(&obj, 3));
    c.ai = &smart; c.pet = true; assert(!evaluate(&obj, 3));
    SmartGameObjectAI smartGo; OtherGameObjectAI otherGo; GameObject go{&smartGo}; obj = {nullptr, &go};
    assert(evaluate(&obj, 3)); assert(!evaluate(&obj, 2));
    go.ai = &otherGo; assert(!evaluate(&obj, 3)); go.ai = nullptr; assert(!evaluate(&obj, 3));
}
'''.replace('BRANCH', branch)
with tempfile.TemporaryDirectory(prefix='sai-phase-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(program)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
