#!/usr/bin/env python3
"""Exercise stored pet revive guards using the real spell effect body."""
from pathlib import Path
import subprocess
import sys
import tempfile
source=(Path(sys.argv[1])/'src/server/game/Spells/SpellEffects.cpp').read_text()
body=source.split('void Spell::EffectResurrectPet(SpellEffIndex /*effIndex*/)',1)[1].split('void Spell::EffectDestroyAllTotems',1)[0]
code=r'''
#include <cassert>
using uint32=unsigned; using uint8=unsigned char;
enum { SPELL_EFFECT_HANDLE_HIT=1, CLASS_HUNTER=3, HUNTER_PET=1, PET_LOAD_BY_ID=0, CHAR_SEL_CHAR_PET_BY_ID=1, OBJECT_FIELD_DYNAMIC_FLAGS=1, UNIT_DYNFLAG_NONE=0, UNIT_FIELD_FLAGS=2, UNIT_FLAG_SKINNABLE=1, ALIVE=1, UNIT_STATE_ALL_STATE=15, UNIT_STATE_IGNORE_PATHFINDING=1 };
struct Field { uint32 value=0; uint32 GetUInt32(){return value;} uint8 GetUInt8(){return value;} };
struct Query { Field fields[16]; Field* Fetch(){return fields;} } query;
struct Stmt { uint32 owner=0,id=0; void setUInt32(int i,uint32 v){ (i==0?owner:id)=v; } } stmt;
struct DB { bool exists=true; Stmt* GetPreparedStatement(int){return &stmt;} Query* Query(Stmt* s){ return exists && s->owner==7 && s->id==42 ? &query : nullptr; } };
using CharacterDatabasePreparedStatement=Stmt; using PreparedQueryResult=struct Query*;
DB CharacterDatabase;
struct Guid { unsigned GetCounter() {return 7;} };
struct Player; struct Pet;
struct Map { void CreatureRelocation(Pet*,float,float,float,float) {} };
struct Player { Pet* pet=nullptr; bool vehicle=false,teleport=false,world=true, guid=false, mounted=false, alive=true; unsigned cls=CLASS_HUNTER,id=42,temp=42; Map map;
 Player* ToPlayer(){return this;} Pet* GetPet(){return pet;} int GetClass(){return cls;} bool GetVehicle(){return vehicle;} bool IsBeingTeleported(){return teleport;}
 bool IsInWorld(){return world;} bool GetPetGUID(){return guid;} unsigned GetCurrentPetId(){return id;} Guid GetGUID(){return {};}
 bool IsPetNeedBeTemporaryUnsummoned(){return !world || !alive || mounted;}
 unsigned GetTemporaryUnsummonedPetNumber(){return temp;} void SetTemporaryUnsummonedPetNumber(unsigned n){temp=n;}
 void GetPosition(float&x,float&y,float&z){x=y=z=0;} Map* GetMap(){return &map;} float GetOrientation(){return 0;}
};
struct Pet { Player* owner; bool alive=false; unsigned hp=0; explicit Pet(Player*p):owner(p){} bool LoadPetFromDB(int,unsigned id){if(owner->IsPetNeedBeTemporaryUnsummoned()){owner->temp=id;return false;} owner->pet=this;owner->guid=true;return true;}
 bool IsAlive(){return alive;} void SetUInt32Value(int,int){} void RemoveFlag(int,int){} void setDeathState(int){alive=true;} void ClearUnitState(unsigned){}
 unsigned CountPctFromMaxHealth(int n){return n;} void SetHealth(unsigned n){hp=n;} void SavePetToDB(){}
};
struct Spell { Player* m_caster; int damage=50,effectHandleMode=SPELL_EFFECT_HANDLE_HIT; void EffectResurrectPet(int) BODY };
int main(){
 for(int scenario=0;scenario<9;++scenario){
  Player p; query.fields[10].value=0; query.fields[15].value=HUNTER_PET; CharacterDatabase.exists=true;
  switch(scenario){case 1:p.vehicle=true;break;case 2:p.teleport=true;break;case 3:p.id=0;break;case 4:query.fields[10].value=10;break;case 5:query.fields[15].value=2;break;case 6:p.guid=true;break;case 7:p.cls=4;break;case 8:CharacterDatabase.exists=false;break;}
  Spell spell{&p}; spell.EffectResurrectPet(0);
  if(scenario==0){assert(p.pet&&p.pet->alive&&p.pet->hp==50&&p.temp==0);delete p.pet;} else assert(!p.pet&&p.temp==42);
 }
 Player p; Pet loaded(&p); p.pet=&loaded; Spell s{&p}; s.EffectResurrectPet(0); assert(loaded.alive&&loaded.hp==50);
 CharacterDatabase.exists=true; query.fields[10].value=0; query.fields[15].value=HUNTER_PET;
 Player mounted; mounted.mounted=true; mounted.temp=77; Spell mountedSpell{&mounted};
 mountedSpell.EffectResurrectPet(0); assert(!mounted.pet && mounted.temp==77);
 Player dead; dead.alive=false; dead.temp=77; Spell deadSpell{&dead};
 deadSpell.EffectResurrectPet(0); assert(!dead.pet && dead.temp==77);
}
'''.replace('BODY',body)
with tempfile.TemporaryDirectory(prefix='pet-revive-') as directory:
    cpp=Path(directory)/'test.cpp'; binary=Path(directory)/'test'; cpp.write_text(code)
    subprocess.run([sys.argv[2],'-std=c++20','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(cpp),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
