#!/usr/bin/env python3
"""Guard fixed 32-byte SRP6 verifier/salt hex encoding in AuthSession."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]

auth = (root / "src/server/authserver/Server/AuthSession.cpp").read_text()
assert "_accountInfo.v = v.AsHexStr();" not in auth
assert "_accountInfo.s = s.AsHexStr();" not in auth
v_line = "_accountInfo.v = ByteArrayToHexStr(v.ToByteArray<Trinity::Crypto::SRP6::VERIFIER_LENGTH>(true), true);"
s_line = "_accountInfo.s = ByteArrayToHexStr(s.ToByteArray<Trinity::Crypto::SRP6::SALT_LENGTH>(true), true);"
assert v_line in auth
assert s_line in auth
assert "HexStrToByteArray<Trinity::Crypto::SRP6::SALT_LENGTH>(_accountInfo.s, true)" in auth
assert "HexStrToByteArray<Trinity::Crypto::SRP6::VERIFIER_LENGTH>(_accountInfo.v, true)" in auth

source = r'''
#include <array>
#include <cassert>
#include <cstdint>
#include <string>

using uint8 = std::uint8_t;

template <size_t Size>
struct BigNumberLike
{
    std::array<uint8, Size> little{};

    template <size_t N>
    std::array<uint8, N> ToByteArray(bool littleEndian = true) const
    {
        std::array<uint8, N> out{};
        for (size_t i = 0; i < N && i < Size; ++i)
            out[i] = littleEndian ? little[i] : little[N - 1 - i];
        return out;
    }
};

template <size_t N>
std::string ByteArrayToHexStr(std::array<uint8, N> const& bytes, bool reverse = false)
{
    static char const digits[] = "0123456789ABCDEF";
    std::string out;
    out.reserve(N * 2);
    if (reverse)
    {
        for (size_t i = N; i > 0; --i)
        {
            out.push_back(digits[bytes[i - 1] >> 4]);
            out.push_back(digits[bytes[i - 1] & 0xF]);
        }
    }
    else
    {
        for (size_t i = 0; i < N; ++i)
        {
            out.push_back(digits[bytes[i] >> 4]);
            out.push_back(digits[bytes[i] & 0xF]);
        }
    }
    return out;
}

template <size_t N>
std::array<uint8, N> HexStrToByteArray(std::string const& hex, bool reverse = false)
{
    assert(hex.size() == N * 2);
    std::array<uint8, N> out{};
    auto nibble = [](char c) -> uint8 { return c <= '9' ? c - '0' : c - 'A' + 10; };
    for (size_t i = 0; i < N; ++i)
    {
        size_t const p = reverse ? hex.size() - 2 - 2 * i : 2 * i;
        out[i] = uint8((nibble(hex[p]) << 4) | nibble(hex[p + 1]));
    }
    return out;
}

struct AccountInfo
{
    std::string v;
    std::string s;
};

namespace Trinity
{
namespace Crypto
{
struct SRP6
{
    static constexpr size_t VERIFIER_LENGTH = 32;
    static constexpr size_t SALT_LENGTH = 32;
};
}
}

int main()
{
    BigNumberLike<32> v, s;
    // Leading zero bytes used to make AsHexStr() produce short/odd hex strings.
    v.little[30] = 0x12;
    v.little[0] = 0x34;
    s.little[30] = 0xAB;
    AccountInfo _accountInfo;
''' + "\n    " + v_line + "\n    " + s_line + r'''
    assert(_accountInfo.v.size() == 64);
    assert(_accountInfo.s.size() == 64);
    assert(_accountInfo.v.substr(0, 2) == "00");
    assert(_accountInfo.v.substr(2, 2) == "12");
    assert(_accountInfo.v.substr(62, 2) == "34");
    assert(_accountInfo.s.substr(0, 2) == "00");
    assert(_accountInfo.s.substr(2, 2) == "AB");

    auto vParsed = HexStrToByteArray<32>(_accountInfo.v, true);
    auto sParsed = HexStrToByteArray<32>(_accountInfo.s, true);
    assert(vParsed == v.little);
    assert(sParsed == s.little);
}
'''

with tempfile.TemporaryDirectory(prefix="loa-srp6-padding-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: SRP6 verifier and salt hex strings are fixed 32-byte values")
