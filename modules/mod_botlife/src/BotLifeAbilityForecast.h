#ifndef BOTLIFE_ABILITY_FORECAST_H
#define BOTLIFE_ABILITY_FORECAST_H
class Player;
class Creature;
namespace BotLife
{
// Read-only, diagnostic-only. Never changes CombatAssessment admission.
void LogAbilityForecast(Player& bot, Creature& enemy, float physicalDps);
}
#endif
