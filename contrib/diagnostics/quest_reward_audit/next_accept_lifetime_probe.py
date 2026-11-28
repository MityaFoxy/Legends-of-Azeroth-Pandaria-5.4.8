#!/usr/bin/env python3
"""Probe extracted quest code with a simulated deferred removal during auto-accept.

Returns nonzero when callbacks or quest details use an object after it has been
marked for removal. The simulated callback is not evidence of a live script.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]
source = (root / 'src/server/game/Entities/Player/Player.cpp').read_text()
accept = source.split('void Player::AddQuestAndCheckCompletion(', 1)[1].split('\nvoid Player::AddQuest(', 1)[0]
accept = 'void Player::AddQuestAndCheckCompletion(' + accept
reward = source.split('void Player::RewardQuest(', 1)[1].split('\nvoid Player::FailQuest(', 1)[0]
block = reward.split('    if (questGiver && questGiver->IsWorldObject())', 1)[1].split('    SendQuestGiverStatusMultiple();', 1)[0]
block = 'if (questGiver && questGiver->IsWorldObject())' + block
program = r'''
#include <cassert>
#include <cstdint>
#include <iostream>
using uint32 = uint32_t;
constexpr int TYPEID_UNIT=1, TYPEID_GAMEOBJECT=2, QUEST_STATUS_REWARDED=3;
struct Player; struct Quest; struct Creature; struct GameObject;
int removed_gettype=0, removed_guid=0, removed_accept=0, removed_reward=0;
struct Quest { bool IsAutoAccept() const { return true; } uint32 GetQuestId() const { return 2; } };
struct AI { bool* removed; void OnQuestAccept(Player*, Quest const*) { if (*removed) ++removed_accept; }
    void OnQuestReward(Player*, Quest const*, uint32) { if (*removed) ++removed_reward; } };
struct Object { bool removed=false; AI ai{&removed}; virtual ~Object()=default;
    bool IsWorldObject() const { return true; } virtual int type() const=0;
    int GetTypeId() const { if (removed) ++removed_gettype; return type(); }
    int GetGUID() const { if (removed) ++removed_guid; return 123; }
    virtual Creature* ToCreature() { return nullptr; } virtual GameObject* ToGameObject() { return nullptr; }
};
struct Creature : Object { int type() const override { return TYPEID_UNIT; }
    Creature* ToCreature() override { return this; } struct AI* AI() { return &ai; } };
struct GameObject : Object { int type() const override { return TYPEID_GAMEOBJECT; }
    GameObject* ToGameObject() override { return this; } struct AI* AI() { return &ai; } };
struct Menu { int details=0; void SendQuestGiverQuestDetails(Quest const*, int, bool, bool) { ++details; }
    void ClearMenus() {} };
struct ObjectManager { bool IsBrokenQuest(uint32) { return false; } } obj;
ObjectManager* sObjectMgr=&obj;
struct Scripts { void OnQuestStatusChange(Player*, Quest const*, int, int) {}
    void OnPlayerQuestRewarded(Player*, Quest const*) {} } scripts;
Scripts* sScriptMgr=&scripts;
struct Player {
    Menu menu; Menu* PlayerTalkClass=&menu; Quest next;
    bool simulate_removal=false;
    void AddQuest(Quest const*, Object* giver) { if (simulate_removal) giver->removed=true; }
    bool CanCompleteQuest(uint32) { return false; }
    void CompleteQuest(uint32, bool, bool) {}
    bool CanTakeQuest(Quest const*, bool) { return true; }
    bool CanAddQuest(Quest const*, bool) { return true; }
    Quest const* GetNextQuest(Object*, Quest const*) { return &next; }
    void AddQuestAndCheckCompletion(Quest const*, Object*);
    void reward(Object* questGiver, Quest const* quest, uint32 reward) { int oldStatus=0; @BLOCK@ }
};
@ACCEPT@
int main(int argc, char** argv) {
    assert(argc == 3);
    Player p; p.simulate_removal = argv[1][0] == '1'; Quest q;
    Creature creature; GameObject go; Object* giver = argv[2][0] == 'c' ? static_cast<Object*>(&creature) : static_cast<Object*>(&go);
    p.reward(giver, &q, 0);
    int violations = removed_gettype + removed_guid + removed_accept + removed_reward;
    std::cout << "gettype=" << removed_gettype << " guid=" << removed_guid << " accept=" << removed_accept
              << " reward=" << removed_reward << " details=" << p.menu.details << '\n';
    if (!p.simulate_removal) { assert(violations == 0 && p.menu.details == 1); return 0; }
    return violations ? 1 : 0;
}
'''.replace('@BLOCK@', block).replace('@ACCEPT@', accept)
with tempfile.TemporaryDirectory(prefix='loa-next-accept-probe-') as directory:
    cpp = Path(directory) / 'probe.cpp'
    binary = Path(directory) / 'probe'
    cpp.write_text(program)
    subprocess.run([compiler, '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                    str(cpp), '-o', str(binary)], check=True)
    env = dict(os.environ, ASAN_OPTIONS='halt_on_error=1:detect_leaks=1:symbolize=0', UBSAN_OPTIONS='halt_on_error=1')
    found = False
    for kind in ('creature', 'gameobject'):
        normal = subprocess.run([str(binary), '0', kind], text=True, capture_output=True, env=env, timeout=20, check=True)
        removed = subprocess.run([str(binary), '1', kind], text=True, capture_output=True, env=env, timeout=20)
        if removed.returncode not in (0, 1):
            raise RuntimeError(f'{kind}: probe or sanitizer failed: {removed.stderr}')
        print(f'{kind}: normal: {normal.stdout.strip()}; removal: {removed.stdout.strip()}')
        found |= removed.returncode == 1
    if found:
        print('FINDING: simulated deferred removal was followed by object use; not a live reproduction')
        raise SystemExit(1)
    print('PASS: no simulated removed-object use')
