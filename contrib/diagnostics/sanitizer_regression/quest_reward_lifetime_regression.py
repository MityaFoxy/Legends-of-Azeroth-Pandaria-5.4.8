#!/usr/bin/env python3
"""Exercise the existing post-reward questgiver block with deleting callbacks.

This harness extracts the real dispatch block, but mocks world, rewards and Lua;
it does not establish reward persistence, packet behavior or Eluna parity.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
source = (root / 'src/server/game/Entities/Player/Player.cpp').read_text()
reward = source.split('void Player::RewardQuest(', 1)[1].split('void Player::FailQuest(', 1)[0]
block = reward.split('    if (questGiver && questGiver->IsWorldObject())', 1)[1].split('    SendQuestGiverStatusMultiple();', 1)[0]
block = 'if (questGiver && questGiver->IsWorldObject())' + block
program = r'''
#include <cassert>
#include <cstdint>
#include <vector>
using uint32 = std::uint32_t;
constexpr int QUEST_STATUS_REWARDED = 3;
struct Player; struct Quest; struct Object; struct Creature; struct GameObject;
std::vector<int> events;
struct Quest { bool IsAutoAccept() const { return false; } };
struct Menu { void SendQuestGiverQuestDetails(Quest const*, int, bool, bool) {} void ClearMenus() {} };
struct AIImpl { Object* target = nullptr; bool erase = false; void OnQuestReward(Player*, Quest const*, uint32); };
struct Object { virtual ~Object() = default; bool IsWorldObject() const { return true; }
    virtual Creature* ToCreature() { return nullptr; } virtual GameObject* ToGameObject() { return nullptr; }
    int guid = 1; int GetGUID() const { return guid; } };
struct Creature : Object { AIImpl* impl; explicit Creature(AIImpl* ai) : impl(ai) {}
    Creature* ToCreature() override { return this; } AIImpl* AI() { return impl; } };
struct GameObject : Object { AIImpl* impl; explicit GameObject(AIImpl* ai) : impl(ai) {}
    GameObject* ToGameObject() override { return this; } AIImpl* AI() { return impl; } };
void AIImpl::OnQuestReward(Player*, Quest const*, uint32) { events.push_back(1); if (erase) delete target; }
struct Scripts { void OnQuestStatusChange(Player*, Quest const*, int, int) { events.push_back(2); }
    void OnPlayerQuestRewarded(Player*, Quest const*) { events.push_back(3); } } scripts;
Scripts* sScriptMgr = &scripts;
struct Player { Menu menu; Menu* PlayerTalkClass = &menu;
    Quest const* GetNextQuest(Object*, Quest const*) { return nullptr; }
    bool CanTakeQuest(Quest const*, bool) { return false; }
    bool CanAddQuest(Quest const*, bool) { return false; }
    void AddQuestAndCheckCompletion(Quest const*, Object*) {}
    void dispatch(Object* questGiver, Quest const* quest, uint32 reward) { int oldStatus=0; BLOCK }
};
int main() {
    Player player; Quest quest; AIImpl ai;
    for (int type=0; type<2; ++type) {
        Object* object = type ? static_cast<Object*>(new GameObject(&ai)) : static_cast<Object*>(new Creature(&ai));
        ai.target=object; ai.erase=true; events.clear();
        player.dispatch(object, &quest, 0);
        assert((events == std::vector<int>{1,2,3}));
    }
    events.clear(); player.dispatch(nullptr, &quest, 0);
    assert((events == std::vector<int>{2,3}));
}
'''.replace('BLOCK', block)
with tempfile.TemporaryDirectory(prefix='quest-reward-lifetime-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(program)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
    if '--verify-mutation' in sys.argv[3:]:
        needle = '    sScriptMgr->OnQuestStatusChange(this, quest, oldStatus, QUEST_STATUS_REWARDED);'
        assert needle in program
        cpp.write_text(program.replace(needle, '    if (questGiver) { volatile int stale = questGiver->GetGUID(); (void)stale; }\n' + needle, 1))
        subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
        mutated = subprocess.run([str(binary)], capture_output=True, text=True)
        assert mutated.returncode != 0 and 'heap-use-after-free' in mutated.stderr, mutated.stderr
