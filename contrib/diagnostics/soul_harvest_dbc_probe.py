#!/usr/bin/env python3
"""Check local SpellEffect.dbc targeting for Soul Harvest (no database writes)."""
import hashlib
from pathlib import Path
import struct
import sys

if len(sys.argv) != 2:
    raise SystemExit('Expected path to local SpellEffect.dbc')
path = Path(sys.argv[1])
data = path.read_bytes()
if len(data) < 20:
    raise SystemExit('Truncated DBC header')
magic, count, fields, size, strings = struct.unpack_from('<4s4I', data)
if magic != b'WDBC' or fields != 30 or size != 120 or len(data) != 20 + count * size + strings:
    raise SystemExit('Unexpected DBC format or length')
effects = []
for index in range(count):
    row = struct.unpack_from('<30I', data, 20 + index * size)
    if row[27] == 101976:
        effects.append((row[28], row[2], row[4], row[25], row[26]))
expected = [(0, 6, 4, 1, 0), (1, 6, 88, 1, 0)]
if sorted(effects) != expected:
    raise SystemExit(f'Unexpected Soul Harvest effects: {sorted(effects)}')
print(f'PASS: both Soul Harvest aura effects target caster; SHA256={hashlib.sha256(data).hexdigest()}')
print('DBC target data alone does not prove live aura delivery, health ticks or client build identity')
