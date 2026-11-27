// Standalone research model, not linked to the server and not its scoring algorithm.
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>

struct Instance { int bonus; };
struct Context { int bot; int spec; int itemTemplate; Instance const* candidate; Instance const* equipped; int provenance; };
using Provider = double (*)(Context const&);

template<bool Enabled>
double score(double baseline, Context const& context, Provider provider)
{
    if constexpr (!Enabled)
        return baseline;
    if (!provider)
        return baseline;
    double const extra = provider(context);
    if (!std::isfinite(extra) || !std::isfinite(baseline + extra))
        return baseline;
    return baseline + extra;
}

double bonus(Context const& c) { return c.candidate ? c.candidate->bonus : 0; }
double invalid(Context const&) { return std::numeric_limits<double>::quiet_NaN(); }

int main()
{
    Instance a{5}, b{-7}, equipped{0};
    Context c{1, 2, 123, &a, &equipped, 0};
    assert(score<false>(100, c, bonus) == 100);
    assert(score<true>(100, c, nullptr) == 100);
    assert(score<true>(100, c, invalid) == 100);
    assert(score<true>(100, c, bonus) == 105);
    c.candidate = &b;
    assert(score<true>(100, c, bonus) == 93);
    c.candidate = nullptr;
    assert(score<true>(100, c, bonus) == 100);
    // No cache: a deleted/reloaded item is represented by a newly supplied pointer.
    Instance reloaded{9}; c.candidate = &reloaded;
    assert(score<true>(100, c, bonus) == 109);
    for (int bots : {100, 500})
    {
        for (bool enabled : {false, true})
        {
            volatile double sink = 0;
            auto start = std::chrono::steady_clock::now();
            for (int iteration = 0; iteration < 10000; ++iteration)
                for (int bot = 0; bot < bots; ++bot)
                {
                    c.bot = bot;
                    sink += enabled ? score<true>(bot, c, bonus) : score<false>(bot, c, bonus);
                }
            auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now() - start).count();
            std::cout << "model bots=" << bots << " enabled=" << enabled << " ns/call="
                      << double(ns) / (bots * 10000) << " checksum=" << sink << '\n';
        }
    }
}
