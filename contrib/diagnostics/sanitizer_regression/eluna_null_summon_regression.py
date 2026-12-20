#!/usr/bin/env python3
"""Exercise actual Lua Push overloads with missing and present summons."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / 'src/server/game/LuaEngine/LuaEngine.h').read_text()
pet = source.split('void Push(lua_State* L, Pet const* pet)', 1)[1].split('void Push(lua_State* L, TempSummon const* summon)', 1)[0]
summon = source.split('void Push(lua_State* L, TempSummon const* summon)', 1)[1].split('void Push(lua_State* L, Unit const* unit)', 1)[0]
code = r'''
#include <cassert>
struct lua_State { int nils=0, creatures=0; };
struct Creature {};
struct Pet { Creature creature; Creature const* ToCreature() const {return &creature;} };
struct TempSummon { Creature creature; Creature const* ToCreature() const {return &creature;} };
struct Eluna {
 void Push(lua_State* L) {++L->nils;}
 void Push(lua_State* L, Creature const* c) {assert(c); ++L->creatures;}
 void Push(lua_State* L, Pet const* pet) %PET%
 void Push(lua_State* L, TempSummon const* summon) %SUMMON%
};
int main() {
 lua_State L; Eluna eluna; Pet pet; TempSummon summon;
 eluna.Push(&L, static_cast<Pet const*>(nullptr));
 eluna.Push(&L, static_cast<TempSummon const*>(nullptr));
 assert(L.nils==2 && L.creatures==0);
 eluna.Push(&L, &pet); eluna.Push(&L, &summon);
 assert(L.nils==2 && L.creatures==2);
}
'''.replace('%PET%', pet).replace('%SUMMON%', summon)
with tempfile.TemporaryDirectory(prefix='eluna-null-summon-') as directory:
    cpp=Path(directory)/'test.cpp'; binary=Path(directory)/'test'; cpp.write_text(code)
    subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                    '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
    env = dict(os.environ, UBSAN_OPTIONS='halt_on_error=1', ASAN_OPTIONS='halt_on_error=1:detect_leaks=1')
    subprocess.run([str(binary)], env=env, check=True)
    for variable in ('pet', 'summon'):
        guard = f'if (!{variable})\n            {{\n                Push(L);\n                return;\n            }}\n            '
        assert guard in code
        cpp.write_text(code.replace(guard, '', 1))
        subprocess.run([sys.argv[2], '-std=c++20', '-fsanitize=address,undefined',
                        '-fno-omit-frame-pointer', str(cpp), '-o', str(binary)], check=True)
        broken = subprocess.run([str(binary)], env=env, capture_output=True, text=True)
        assert broken.returncode != 0 and 'runtime error' in broken.stderr, variable
print('PASS: missing pet and summon become Lua nil; live objects retain creature conversion')
