#!/usr/bin/env python3
"""Exercise currency preflight before representative reward mutations."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
source = (root / 'src/server/game/Entities/Player/Player.cpp').read_text()
helper_start = 'static bool HasValidQuestRewardCurrencies(Quest const* quest)'
helper = ''
if helper_start in source:
    helper = helper_start + source.split(helper_start, 1)[1].split('\n}\n', 1)[0] + '\n}'
eligibility = source.split('bool Player::CanRewardQuest(Quest const* quest, bool msg)\n{', 1)[1].split(
    '    // not auto complete quest', 1)[0]
reward = source.split('void Player::RewardQuest(Quest const* quest, uint32 reward, Object* questGiver, bool announce)\n{', 1)[1].split(
    '    //this THING', 1)[0]
loop_start = '    for (uint8 i = 0; i < QUEST_REWARD_CURRENCY_COUNT; ++i)'
currency_loop = source.split(loop_start, 1)[1].split('    if (uint32 skill = quest->GetRewardSkillId())', 1)[0]
currency_loop = loop_start + currency_loop
program = r'''
#include <array>
#include <cassert>
#include <cstdint>
#include <string>
using uint8 = uint8_t; using uint32 = uint32_t;
constexpr uint32 QUEST_REWARD_CURRENCY_COUNT = 4, CURRENCY_FLAG_HIGH_PRECISION = 1, CURRENCY_PRECISION = 100;
struct Quest {
    std::array<uint32, 4> RewardCurrencyId{}, RewardCurrencyCount{};
    uint32 GetRewMailTemplateId() const { return 0; }
};
struct Object {};
struct QuestGiverReference { explicit QuestGiverReference(Object*) {} };
enum MailMessageType { MAIL_NORMAL };
struct MailSender { explicit MailSender(Object*) {} MailSender(MailMessageType, uint32) {} };
struct CurrencyTypesEntry { uint32 ID; uint32 Flags; };
struct Store {
    CurrencyTypesEntry normal{1, 0}, precise{2, CURRENCY_FLAG_HIGH_PRECISION};
    CurrencyTypesEntry const* LookupEntry(uint32 id) const {
        return id == 1 ? &normal : id == 2 ? &precise : nullptr;
    }
} sCurrencyTypesStore;
@HELPER@
struct Player {
    int removed = 0, items = 0, currency = 0, teleport = 0;
    bool eligible(Quest const* quest) { @ELIGIBILITY@ return true; }
    void ModifyCurrency(uint32, uint32 value) { currency += value; }
    void reward(Quest const* quest) {
        Object* questGiver = nullptr;
        @REWARD@
        // Representative operations preceding the real currency loop.
        ++teleport; ++removed; ++items;
        @CURRENCY_LOOP@
    }
};
int main(int argc, char** argv) {
    assert(argc == 2);
    Quest invalid{{1, 999, 0, 0}, {4, 7, 0, 0}};
    Player bad;
    if (std::string(argv[1]) == "eligibility")
        assert(!bad.eligible(&invalid));
    else {
        bad.reward(&invalid);
        assert(bad.teleport == 0 && bad.removed == 0 && bad.items == 0 && bad.currency == 0);
    }
    Quest valid{{1, 2, 0, 0}, {4, 3, 0, 0}};
    Player good;
    assert(good.eligible(&valid)); good.reward(&valid);
    assert(good.teleport == 1 && good.removed == 1 && good.items == 1 && good.currency == 304);
    Quest empty{}; Player no_currency;
    assert(no_currency.eligible(&empty)); no_currency.reward(&empty);
    assert(no_currency.removed == 1 && no_currency.currency == 0);
}
'''.replace('@HELPER@', helper).replace('@ELIGIBILITY@', eligibility).replace('@REWARD@', reward).replace('@CURRENCY_LOOP@', currency_loop)
with tempfile.TemporaryDirectory(prefix='quest-reward-currency-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(program)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    for mode in ([sys.argv[3]] if len(sys.argv) > 3 else ("eligibility", "direct")):
        subprocess.run([str(binary), mode], check=True)
print('PASS: invalid currency prevents representative partial reward; valid rewards remain allowed')
