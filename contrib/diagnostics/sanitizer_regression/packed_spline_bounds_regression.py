#!/usr/bin/env python3
"""Guard packed spline bounds, transport-local coordinates and monster-move packet encoding."""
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


move_init_h = (root / "src/server/game/Movement/Spline/MoveSplineInit.h").read_text()
move_init_cpp = (root / "src/server/game/Movement/Spline/MoveSplineInit.cpp").read_text()
packet_cpp = (root / "src/server/game/Movement/Spline/MovementPacketBuilder.cpp").read_text()

fits_packed = method(move_init_cpp, "bool FitsPackedPath(PointsArray const& path, bool cyclic)")
transport_transform = method(move_init_cpp, "Vector3 TransportPathTransform::operator()(Vector3 input)")
write_linear = method(packet_cpp, "void WriteLinearPath(Spline<int32> const& spline, ByteBuffer& data)")
write_catmull = method(packet_cpp, "static void WriteCatmullRomPath(Spline<int32> const& spline, ByteBuffer& data)")
write_catmull_cyclic = method(packet_cpp, "static void WriteCatmullRomCyclicPath(Spline<int32> const& spline, ByteBuffer& data)")
monster_type = method(packet_cpp, "MonsterMoveType PacketBuilder::GetMonsterMoveType(MoveSpline const& moveSpline)")
write_monster_move = method(packet_cpp, "void PacketBuilder::WriteMonsterMove(const MoveSpline& moveSpline, WorldPacket& data, Unit* unit)")

launch = method(move_init_cpp, "int32 MoveSplineInit::Launch()")
validate_at = launch.index("if (!args.Validate(unit))")
packed_at = launch.index("FitsPackedPath(args.path, args.flags.cyclic)")
initialize_at = launch.index("move_spline.Initialize(args);")
assert validate_at < packed_at < initialize_at
# Launch must first replace path[0] with the real local position (transport
# offsets on a transport) before bounds-checking the path.
assert launch.index("args.path[0] = real_position;") < packed_at
assert "real_position.x = unit->GetTransOffsetX();" in launch
assert "if (!args.flags.uncompressedPath && !FitsPackedPath(args.path, args.flags.cyclic))" in launch
assert "args.flags.uncompressedPath = true;" in launch
assert "LogUnpackedPath(unit, args.path);" in launch
assert "args.TransformForTransport = unit->GetTransGUID();" in move_init_cpp
assert "TransportPathTransform(unit, args.TransformForTransport)" in move_init_h
assert "DisableTransportPathTransformations" in move_init_h
assert "appendPackXYZ(offset.x, offset.y, offset.z)" in write_linear
assert "UncompressedPath" in write_monster_move

source = r'''
#include <cassert>
#include <cmath>
#include <cstdint>
#include <vector>

namespace G3D
{
    struct Vector3
    {
        float x = 0.0f;
        float y = 0.0f;
        float z = 0.0f;

        Vector3 operator+(Vector3 const& other) const { return {x + other.x, y + other.y, z + other.z}; }
        Vector3 operator-(Vector3 const& other) const { return {x - other.x, y - other.y, z - other.z}; }
        Vector3 operator/(float value) const { return {x / value, y / value, z / value}; }
    };
}

namespace Movement
{
    using uint8 = std::uint8_t;
    using int8 = std::int8_t;
    using uint32 = std::uint32_t;
    using int32 = std::int32_t;
    using Vector3 = G3D::Vector3;

    using PointsArray = std::vector<Vector3>;

    struct ObjectGuid
    {
        std::vector<uint8> bytes = std::vector<uint8>(8, 0);
        uint8 operator[](int index) const { return bytes[index]; }
    };

    enum MonsterMoveType
    {
        MonsterMoveNormal = 0,
        MonsterMoveStop = 1,
        MonsterMoveFacingPoint = 2,
        MonsterMoveFacingTarget = 3,
        MonsterMoveFacingAngle = 4
    };

    struct ByteBuffer
    {
        struct PackedOffset
        {
            float x = 0.0f;
            float y = 0.0f;
            float z = 0.0f;
            uint32 packed = 0;
        };

        struct BitField
        {
            std::size_t value = 0;
            int bits = 0;
        };

        std::vector<float> floats;
        std::vector<uint32> u32s;
        std::vector<int8> seats;
        std::vector<bool> bits;
        std::vector<BitField> bitFields;
        std::vector<uint8> byteSeqs;
        std::vector<PackedOffset> packedOffsets;
        std::size_t flushes = 0;

        ByteBuffer& operator<<(float value) { floats.push_back(value); return *this; }
        ByteBuffer& operator<<(uint32 value) { u32s.push_back(value); return *this; }
        ByteBuffer& operator<<(int8 value) { seats.push_back(value); return *this; }

        void WriteBit(bool value) { bits.push_back(value); }
        void WriteBits(std::size_t value, int bitsCount) { bitFields.push_back({value, bitsCount}); }
        void FlushBits() { ++flushes; }
        void WriteByteSeq(uint8 value) { byteSeqs.push_back(value); }

        void appendPackXYZ(float x, float y, float z)
        {
            uint32 packed = 0;
            packed |= uint32(int(x / 0.25f) & 0x7FF);
            packed |= uint32(int(y / 0.25f) & 0x7FF) << 11;
            packed |= uint32(int(z / 0.25f) & 0x3FF) << 22;
            packedOffsets.push_back({x, y, z, packed});
        }
    };

    struct WorldPacket : ByteBuffer { };

    struct MoveSplineFlag
    {
        enum eFlags : uint32
        {
            None = 0,
            Catmullrom = 0x00000800,
            Cyclic = 0x00001000,
            Enter_Cycle = 0x00002000,
            TransportEnter = 0x00008000,
            UncompressedPath = 0x00400000,
            Animation = 0x01000000,
            Parabolic = 0x02000000,
            Final_Point = 0x04000000,
            Final_Target = 0x08000000,
            Final_Angle = 0x10000000,
            Mask_Final_Facing = Final_Point | Final_Target | Final_Angle
        };

        bool cyclic = false;
        bool enterCycle = false;
        bool parabolic = false;
        bool uncompressedPath = false;
        bool transportEnter = false;
        bool finalPoint = false;
        bool finalTarget = false;
        bool finalAngle = false;

        uint32 raw() const
        {
            uint32 value = None;
            if (cyclic) value |= Cyclic;
            if (enterCycle) value |= Enter_Cycle;
            if (transportEnter) value |= TransportEnter;
            if (uncompressedPath) value |= UncompressedPath;
            if (parabolic) value |= Parabolic;
            if (finalPoint) value |= Final_Point;
            if (finalTarget) value |= Final_Target;
            if (finalAngle) value |= Final_Angle;
            return value;
        }

        uint32 operator&(uint32 mask) const { return raw() & mask; }
    };

    struct FacingInfo
    {
        struct
        {
            float x = 0.0f;
            float y = 0.0f;
            float z = 0.0f;
        } f;
        ObjectGuid target;
        float angle = 0.0f;
    };

    struct BasicSpline
    {
        std::vector<Vector3> points;
        int firstPoint = 1;

        int getPointCount() const { return static_cast<int>(points.size()); }
        Vector3 const& getPoint(int index) const { return points[index]; }
        int first() const { return firstPoint; }
    };

    template <typename T>
    using Spline = BasicSpline;

    struct MoveSpline
    {
        Spline<int32> spline;
        MoveSplineFlag splineflags;
        FacingInfo facing;
        int32 duration = 1000;
        float vertical_acceleration = 0.0f;
        uint32 id = 42;

        int32 Duration() const { return duration; }
        uint32 GetId() const { return id; }
    };

    struct TransportBase
    {
        // Simulate a transport-local transform that swaps y/z relative to world.
        void CalculatePassengerOffset(float& x, float& y, float& z) const
        {
            float const localX = x - 1000.0f;
            float const localY = z - 1000.0f;
            float const localZ = y - 1000.0f;
            x = localX;
            y = localY;
            z = localZ;
        }
    };

    struct Unit
    {
        ObjectGuid guid;
        ObjectGuid transport;
        int8 seat = -1;
        TransportBase* directTransport = nullptr;

        ObjectGuid GetGUID() const { return guid; }
        ObjectGuid GetTransGUID() const { return transport; }
        int8 GetTransSeat() const { return seat; }
        TransportBase* GetDirectTransport() const { return directTransport; }
    };

    struct TransportPathTransform
    {
        TransportPathTransform(Unit* owner, bool transformForTransport)
            : _owner(owner), _transformForTransport(transformForTransport) { }

        Vector3 operator()(Vector3 input);

        Unit* _owner;
        bool _transformForTransport;
    };

    struct PacketBuilder
    {
        static void WriteMonsterMove(const MoveSpline& mov, WorldPacket& data, Unit* unit);
        static MonsterMoveType GetMonsterMoveType(MoveSpline const& moveSpline);
    };

''' + fits_packed + "\n" + transport_transform + "\n" + write_linear + "\n" + write_catmull + "\n" + write_catmull_cyclic + "\n" + monster_type + "\n" + write_monster_move + r'''

    void setupSpline(MoveSpline& ms, PointsArray const& path, bool cyclic, bool uncompressed)
    {
        assert(path.size() >= 3);
        std::size_t const count = path.size();
        ms = MoveSpline{};
        ms.spline.firstPoint = 1;
        ms.splineflags.cyclic = cyclic;
        ms.splineflags.enterCycle = cyclic;
        ms.splineflags.uncompressedPath = uncompressed;

        if (cyclic)
        {
            ms.spline.points.resize(count + 3);
            ms.spline.points[0] = path[0] - Vector3{1.0f, 0.0f, 0.0f};
            for (std::size_t i = 0; i < count; ++i)
                ms.spline.points[1 + i] = path[i];
            ms.spline.points[count + 1] = path[1];
            ms.spline.points[count + 2] = path[2];
        }
        else
        {
            ms.spline.points.resize(count + 2);
            ms.spline.points[0] = path[0] - Vector3{1.0f, 0.0f, 0.0f};
            for (std::size_t i = 0; i < count; ++i)
                ms.spline.points[1 + i] = path[i];
            ms.spline.points[count + 1] = path[count - 1];
        }
    }

    bool near(float a, float b) { return std::fabs(a - b) < 1e-4f; }

    bool near(Vector3 const& a, Vector3 const& b)
    {
        return near(a.x, b.x) && near(a.y, b.y) && near(a.z, b.z);
    }
}

using namespace Movement;

int main()
{
    // Packed offsets: 11 signed bits x/y (0.25 yd steps) and 10 signed bits z.
    PointsArray bounds = {{0.0f, 0.0f, 0.0f}, {255.75f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {256.0f, 0.0f, 0.0f};
    assert(!FitsPackedPath(bounds, false));

    bounds = {{0.0f, 0.0f, 0.0f}, {-255.75f, 0.0f, 0.0f}, {0.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {-256.0f, 0.0f, 0.0f};
    assert(!FitsPackedPath(bounds, false));

    bounds = {{0.0f, 0.0f, 0.0f}, {0.0f, 255.75f, 0.0f}, {0.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {0.0f, 256.0f, 0.0f};
    assert(!FitsPackedPath(bounds, false));

    bounds = {{0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, 127.75f}, {0.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {0.0f, 0.0f, 128.0f};
    assert(!FitsPackedPath(bounds, false));

    bounds = {{0.0f, 0.0f, 0.0f}, {0.0f, 0.0f, -127.75f}, {0.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {0.0f, 0.0f, -128.0f};
    assert(!FitsPackedPath(bounds, false));

    // Offsets are measured from the midpoint between first and last point.
    bounds = {{0.0f, 0.0f, 0.0f}, {100.0f, 0.0f, 0.0f}, {400.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {0.0f, 0.0f, 0.0f};
    assert(FitsPackedPath(bounds, false));
    bounds[1] = {-60.0f, 0.0f, 0.0f}; // midpoint 200, offset -260
    assert(!FitsPackedPath(bounds, false));

    // Two-point non-cyclic paths have no intermediate point to pack.
    PointsArray two = {{0.0f, 0.0f, 0.0f}, {1000.0f, 1000.0f, 1000.0f}};
    assert(FitsPackedPath(two, false));
    // Cyclic checks close on path[1]; non-cyclic uses path.back().
    PointsArray cyclic = {{0.0f, 0.0f, 0.0f}, {10.0f, 0.0f, 0.0f}, {270.0f, 0.0f, 0.0f}, {520.0f, 0.0f, 0.0f}};
    assert(FitsPackedPath(cyclic, false));
    assert(!FitsPackedPath(cyclic, true));

    // Transport transforms world path points into transport offsets before the
    // packed-bound check. Here the world path fits the XY/Z limits, but its
    // transport-local z offset (200) overflows the 10-bit Z field.
    TransportBase transport;
    Unit transportUnit;
    transportUnit.directTransport = &transport;
    transportUnit.transport.bytes[0] = 1;
    PointsArray worldPath = {
        {1000.0f, 1000.0f, 1000.0f},
        {1000.0f, 1200.0f, 1000.0f},
        {1400.0f, 1000.0f, 1000.0f}
    };
    TransportPathTransform toLocal(&transportUnit, true);
    PointsArray localPath;
    for (Vector3 const& point : worldPath)
        localPath.push_back(toLocal(point));
    assert(near(localPath[0], {0.0f, 0.0f, 0.0f}));
    assert(near(localPath[1], {0.0f, 0.0f, 200.0f}));
    assert(near(localPath[2], {400.0f, 0.0f, 0.0f}));
    assert(FitsPackedPath(worldPath, false));
    assert(!FitsPackedPath(localPath, false));
    TransportPathTransform disabled(&transportUnit, false);
    assert(near(disabled(worldPath[1]), worldPath[1]));

    // Packet encoding: a fitting compressed path emits packed offsets whose
    // midpoint matches WriteLinearPath, plus transport GUID bytes.
    PointsArray compressedPath = {
        {0.0f, 0.0f, 0.0f}, {10.0f, 10.0f, 0.0f},
        {20.0f, 20.0f, 0.0f}, {30.0f, 30.0f, 0.0f}
    };
    Unit unit;
    unit.transport.bytes = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7};
    for (int i = 0; i < 8; ++i)
        unit.guid.bytes[i] = uint8(0x10 + i);

    MoveSpline spline;
    setupSpline(spline, compressedPath, false, false);
    WorldPacket compressedPacket;
    PacketBuilder::WriteMonsterMove(spline, compressedPacket, &unit);
    assert(compressedPacket.bitFields.size() == 3);
    assert(compressedPacket.bitFields[0].bits == 3 && compressedPacket.bitFields[0].value == 0);
    assert(compressedPacket.bitFields[1].bits == 20 && compressedPacket.bitFields[1].value == 1);
    assert(compressedPacket.bitFields[2].bits == 22 && compressedPacket.bitFields[2].value == 2);
    assert(compressedPacket.packedOffsets.size() == 2);
    assert(near(compressedPacket.packedOffsets[0].x, 5.0f) &&
           near(compressedPacket.packedOffsets[0].y, 5.0f) &&
           near(compressedPacket.packedOffsets[0].z, 0.0f));
    assert(near(compressedPacket.packedOffsets[1].x, -5.0f) &&
           near(compressedPacket.packedOffsets[1].y, -5.0f) &&
           near(compressedPacket.packedOffsets[1].z, 0.0f));
    assert(compressedPacket.floats.size() == 9);
    assert(near(compressedPacket.floats[0], 0.0f) && near(compressedPacket.floats[1], 0.0f));
    assert(near(compressedPacket.floats[6], 30.0f) && near(compressedPacket.floats[7], 30.0f));
    assert(compressedPacket.u32s.size() == 2 &&
           compressedPacket.u32s[0] == 42 && compressedPacket.u32s[1] == 1000);

    // Uncompressed fallback: no packed offsets, all intermediate points are
    // transmitted as raw y/x/z floats and the flag is preserved in the packet.
    PointsArray farPath = {
        {0.0f, 0.0f, 0.0f}, {10.0f, 0.0f, 0.0f},
        {300.0f, 50.0f, 0.0f}, {20.0f, 0.0f, 0.0f}
    };
    assert(!FitsPackedPath(farPath, false));
    setupSpline(spline, farPath, false, true);
    WorldPacket uncompressedPacket;
    PacketBuilder::WriteMonsterMove(spline, uncompressedPacket, &unit);
    assert(uncompressedPacket.bitFields.size() == 3);
    assert(uncompressedPacket.bitFields[0].value == 0 && uncompressedPacket.bitFields[0].bits == 3);
    assert(uncompressedPacket.bitFields[1].value == 3 && uncompressedPacket.bitFields[1].bits == 20);
    assert(uncompressedPacket.bitFields[2].value == 0 && uncompressedPacket.bitFields[2].bits == 22);
    assert(uncompressedPacket.packedOffsets.empty());
    assert(uncompressedPacket.floats.size() == 15);
    // First point fields, then raw y/x/z for path[1], path[2] and path[3].
    assert(near(uncompressedPacket.floats[6], 0.0f) &&
           near(uncompressedPacket.floats[7], 10.0f) &&
           near(uncompressedPacket.floats[8], 0.0f));
    assert(near(uncompressedPacket.floats[9], 50.0f) &&
           near(uncompressedPacket.floats[10], 300.0f) &&
           near(uncompressedPacket.floats[11], 0.0f));
    assert(near(uncompressedPacket.floats[12], 0.0f) &&
           near(uncompressedPacket.floats[13], 20.0f) &&
           near(uncompressedPacket.floats[14], 0.0f));
    assert(uncompressedPacket.u32s.size() == 3);
    assert(uncompressedPacket.u32s[0] == 42);
    assert(uncompressedPacket.u32s[1] == MoveSplineFlag::UncompressedPath);
    assert(uncompressedPacket.u32s[2] == 1000);

    // Cyclic paths use path[1] as the packed closing endpoint: the midpoint
    // and cyclic uncompressed payload follow the same ordering as the bounds check.
    PointsArray cyclicPath = {
        {0.0f, 0.0f, 0.0f}, {10.0f, 0.0f, 0.0f},
        {20.0f, 10.0f, 0.0f}, {30.0f, 0.0f, 0.0f}
    };
    setupSpline(spline, cyclicPath, true, false);
    WorldPacket cyclicPacket;
    PacketBuilder::WriteMonsterMove(spline, cyclicPacket, &unit);
    assert(cyclicPacket.bitFields[2].value == 3 && cyclicPacket.bitFields[2].bits == 22);
    assert(cyclicPacket.packedOffsets.size() == 3);
    assert(near(cyclicPacket.packedOffsets[0].x, -5.0f) &&
           near(cyclicPacket.packedOffsets[0].y, 0.0f) &&
           near(cyclicPacket.packedOffsets[0].z, 0.0f));
    assert(near(cyclicPacket.packedOffsets[1].x, -15.0f) &&
           near(cyclicPacket.packedOffsets[1].y, -10.0f) &&
           near(cyclicPacket.packedOffsets[1].z, 0.0f));
    assert(near(cyclicPacket.packedOffsets[2].x, -25.0f) &&
           near(cyclicPacket.packedOffsets[2].y, 0.0f) &&
           near(cyclicPacket.packedOffsets[2].z, 0.0f));

    setupSpline(spline, cyclicPath, true, true);
    WorldPacket cyclicUncompressed;
    PacketBuilder::WriteMonsterMove(spline, cyclicUncompressed, &unit);
    assert(cyclicUncompressed.bitFields[1].value == 3 && cyclicUncompressed.bitFields[1].bits == 20);
    assert(cyclicUncompressed.bitFields[2].value == 0 && cyclicUncompressed.bitFields[2].bits == 22);
    assert(cyclicUncompressed.packedOffsets.empty());
    assert(cyclicUncompressed.floats.size() == 15);
    assert(near(cyclicUncompressed.floats[7], 10.0f) &&
           near(cyclicUncompressed.floats[9], 10.0f) &&
           near(cyclicUncompressed.floats[13], 30.0f));

    // Both packet forms carry the transport GUID bytes once and the same GUID bytes.
    for (WorldPacket const* packet : {&compressedPacket, &uncompressedPacket, &cyclicPacket})
    {
        assert(packet->byteSeqs.size() == 16);
        for (int i = 0; i < 8; ++i)
        {
            uint8 const guidByte = uint8(0x10 + i);
            uint8 const transByte = uint8(0xA0 + i);
            assert(std::count(packet->byteSeqs.begin(), packet->byteSeqs.end(), guidByte) == 1);
            assert(std::count(packet->byteSeqs.begin(), packet->byteSeqs.end(), transByte) == 1);
        }
        assert(packet->seats.empty());
        assert(packet->flushes == 1);
    }
}
'''
# Make sure vector comparisons and std::count are available.
source = source.replace("#include <cmath>", "#include <algorithm>\n#include <cmath>")

with tempfile.TemporaryDirectory(prefix="loa-packed-spline-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: packed spline bounds, transport-local path transform and compressed/uncompressed packet layout")
