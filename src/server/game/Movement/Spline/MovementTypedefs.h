/*
* This file is part of the Pandaria 5.4.8 Project. See THANKS file for Copyright information
*
* This program is free software; you can redistribute it and/or modify it
* under the terms of the GNU General Public License as published by the
* Free Software Foundation; either version 2 of the License, or (at your
* option) any later version.
*
* This program is distributed in the hope that it will be useful, but WITHOUT
* ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
* FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
* more details.
*
* You should have received a copy of the GNU General Public License along
* with this program. If not, see <http://www.gnu.org/licenses/>.
*/

#ifndef TRINITYSERVER_TYPEDEFS_H
#define TRINITYSERVER_TYPEDEFS_H

#include "Common.h"
#include "UnitDefines.h"
#include <atomic>

namespace G3D
{
    class Vector2;
    class Vector3;
    class Vector4;
}

namespace Movement
{
    using G3D::Vector2;
    using G3D::Vector3;
    using G3D::Vector4;

    UnitMoveType SelectSpeedType(uint32 moveFlags);
    inline uint32 SecToMS(float sec)
    {
        return static_cast<uint32>(sec * 1000.f);
    }

    inline float MSToSec(uint32 ms)
    {
        return ms / 1000.f;
    }

    float computeFallTime(float path_length, bool isSafeFall);
    float computeFallElevation(float t_passed, bool isSafeFall, float start_velocity = 0.0f);

    template<class T, T limit>
    class counter
    {
    public:
        counter() : m_counter(0) { }

        void Increase() { NewId(); }

        T NewId()
        {
            T current = m_counter.load(std::memory_order_relaxed);
            for (;;)
            {
                T next = current == limit ? T(0) : current + 1;
                if (m_counter.compare_exchange_weak(current, next, std::memory_order_relaxed))
                    return next;
            }
        }

        T getCurrent() const { return m_counter.load(std::memory_order_relaxed); }

    private:
        std::atomic<T> m_counter;
    };

    typedef counter<uint32, 0xFFFFFFFF> UInt32Counter;

    extern double gravity;
    extern UInt32Counter splineIdGen;
    extern std::string MovementFlags_ToString(uint32 flags);
    extern std::string MovementFlagsExtra_ToString(uint32 flags);
}

#endif // TRINITYSERVER_TYPEDEFS_H
