#!/usr/bin/env python3
"""Exercise real Playerbot gear-slot aggregation with controlled item templates."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / 'modules/mod_playerbots/src/AI/PlayerbotAI.cpp').read_text()
multiplier = source.split('float PlayerbotAI::GetItemScoreMultiplier(ItemQualities quality)', 1)[1].split(
    'void PlayerbotAI::_fillGearScoreData', 1)[0]
body = source.split('void PlayerbotAI::_fillGearScoreData(Player* player, Item* item, std::vector<uint32>* gearScore, uint32& twoHandScore,\n    bool mixed)', 1)[1].split('bool PlayerbotAI::IsSafe(', 1)[0]
code = r'''
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <vector>
using uint8=std::uint8_t; using uint32=std::uint32_t;
enum ItemQualities { ITEM_QUALITY_POOR, ITEM_QUALITY_NORMAL, ITEM_QUALITY_UNCOMMON, ITEM_QUALITY_RARE, ITEM_QUALITY_EPIC, ITEM_QUALITY_LEGENDARY };
enum { INVTYPE_2HWEAPON, INVTYPE_WEAPON, INVTYPE_WEAPONMAINHAND, INVTYPE_SHIELD, INVTYPE_WEAPONOFFHAND,
 INVTYPE_THROWN, INVTYPE_RANGEDRIGHT, INVTYPE_RANGED, INVTYPE_QUIVER, INVTYPE_RELIC, INVTYPE_HEAD,
 INVTYPE_NECK, INVTYPE_SHOULDERS, INVTYPE_BODY, INVTYPE_CHEST, INVTYPE_WAIST, INVTYPE_LEGS,
 INVTYPE_FEET, INVTYPE_WRISTS, INVTYPE_HANDS, INVTYPE_FINGER, INVTYPE_TRINKET, INVTYPE_CLOAK };
enum { SLOT_MAIN_HAND, EQUIPMENT_SLOT_OFFHAND, EQUIPMENT_SLOT_RANGED, EQUIPMENT_SLOT_HEAD,
 EQUIPMENT_SLOT_NECK, EQUIPMENT_SLOT_SHOULDERS, EQUIPMENT_SLOT_BODY, EQUIPMENT_SLOT_CHEST,
 EQUIPMENT_SLOT_WAIST, EQUIPMENT_SLOT_LEGS, EQUIPMENT_SLOT_FEET, EQUIPMENT_SLOT_WRISTS,
 EQUIPMENT_SLOT_HANDS, EQUIPMENT_SLOT_FINGER1, EQUIPMENT_SLOT_FINGER2, EQUIPMENT_SLOT_TRINKET1,
 EQUIPMENT_SLOT_TRINKET2, EQUIPMENT_SLOT_BACK, SLOT_COUNT };
constexpr int EQUIP_ERR_OK=0;
struct ItemTemplate { uint8 InventoryType; uint32 ItemLevel, Quality; };
struct Item { ItemTemplate const* info; ItemTemplate const* GetTemplate(){return info;} };
struct Player { bool usable=true; int CanUseItem(ItemTemplate const*) {return usable ? 0 : 1;} };
struct PlayerbotAI { static float GetItemScoreMultiplier(ItemQualities quality) %MULTIPLIER%
 static void _fillGearScoreData(Player* player, Item* item, std::vector<uint32>* gearScore, uint32& twoHandScore, bool mixed) %BODY% };
int main() {
 Player p; uint32 twoHand=0; std::vector<uint32> slots(SLOT_COUNT);
 ItemTemplate head{INVTYPE_HEAD,100,ITEM_QUALITY_POOR}, gloves{INVTYPE_HANDS,200,ITEM_QUALITY_POOR};
 Item h{&head}, g{&gloves};
 PlayerbotAI::_fillGearScoreData(&p,&h,&slots,twoHand,false);
 PlayerbotAI::_fillGearScoreData(&p,&g,&slots,twoHand,false);
 assert(slots[EQUIPMENT_SLOT_HEAD]==100 && slots[EQUIPMENT_SLOT_HANDS]==200);
 std::fill(slots.begin(),slots.end(),0);
 PlayerbotAI::_fillGearScoreData(&p,&g,&slots,twoHand,false);
 PlayerbotAI::_fillGearScoreData(&p,&h,&slots,twoHand,false);
 assert(slots[EQUIPMENT_SLOT_HEAD]==100 && slots[EQUIPMENT_SLOT_HANDS]==200);
 p.usable=false; std::fill(slots.begin(),slots.end(),0);
 PlayerbotAI::_fillGearScoreData(&p,&g,&slots,twoHand,false); assert(slots[EQUIPMENT_SLOT_HANDS]==0);
 p.usable=true; gloves.Quality=ITEM_QUALITY_RARE;
 PlayerbotAI::_fillGearScoreData(&p,&g,&slots,twoHand,true); assert(slots[EQUIPMENT_SLOT_HANDS]==uint32(200*1.331f));
 ItemTemplate ring1{INVTYPE_FINGER,80,0}, ring2{INVTYPE_FINGER,60,0}, weapon{INVTYPE_2HWEAPON,90,0};
 Item r1{&ring1},r2{&ring2},w{&weapon};
 PlayerbotAI::_fillGearScoreData(&p,&r2,&slots,twoHand,false); PlayerbotAI::_fillGearScoreData(&p,&r1,&slots,twoHand,false);
 PlayerbotAI::_fillGearScoreData(&p,&w,&slots,twoHand,false);
 assert(slots[EQUIPMENT_SLOT_FINGER1]==80 && slots[EQUIPMENT_SLOT_FINGER2]==60 && twoHand==90);
}
'''.replace('%MULTIPLIER%', multiplier).replace('%BODY%', body)
with tempfile.TemporaryDirectory(prefix='playerbot-gearscore-') as directory:
    cpp = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print('PASS: real gear aggregation keeps hands and head independent')
