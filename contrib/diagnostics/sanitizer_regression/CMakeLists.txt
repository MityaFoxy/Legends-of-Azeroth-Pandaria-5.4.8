cmake_minimum_required(VERSION 3.18)
project(loa_sanitizer_regression LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
add_executable(sanitizer_regression main.cpp)
target_include_directories(sanitizer_regression PRIVATE
  ${LOA_SOURCE_DIR}/src/common/Utilities
  ${LOA_SOURCE_DIR}/src/server/game/Entities/Object
  ${LOA_SOURCE_DIR}/dep/recastnavigation/Detour/Include)
target_compile_options(sanitizer_regression PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer)
target_link_options(sanitizer_regression PRIVATE -fsanitize=address,undefined)
enable_testing()
add_executable(botlife_defeat_regression botlife_defeat_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeDefeatPolicy.cpp)
target_include_directories(botlife_defeat_regression PRIVATE ${LOA_SOURCE_DIR}/modules/mod_botlife/src)
target_compile_options(botlife_defeat_regression PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_defeat_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_defeat_regression COMMAND botlife_defeat_regression)
set_tests_properties(botlife_defeat_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_executable(botlife_ability_budget_regression botlife_ability_budget_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeAbilityBudget.cpp)
target_include_directories(botlife_ability_budget_regression PRIVATE ${LOA_SOURCE_DIR}/modules/mod_botlife/src)
target_compile_options(botlife_ability_budget_regression PRIVATE
  -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_ability_budget_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_ability_budget_regression COMMAND botlife_ability_budget_regression)
set_tests_properties(botlife_ability_budget_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME sanitizer_regression COMMAND sanitizer_regression)
set_tests_properties(sanitizer_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME botlife_defeat_adapter_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_defeat_adapter_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_defeat_adapter_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_effect_preview_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_effect_preview_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_effect_preview_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME botlife_forecast_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_forecast_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_forecast_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME botlife_preview_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_preview_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_preview_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME lifecycle_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/lifecycle_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(lifecycle_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME leak_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/leak_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(leak_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME cleanup_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/cleanup_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(cleanup_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME auction_target_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/auction_target_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(auction_target_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME gameobject_owner_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/gameobject_owner_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(gameobject_owner_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME soak_controller_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/soak_controller_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME botlife_soak_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_soak_regression.py ${LOA_SOURCE_DIR})
add_test(NAME bot_behavior_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/bot_behavior_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(bot_behavior_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME map_script_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/map_script_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(map_script_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME spell_loot_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/spell_loot_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(spell_loot_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME spell_power_cost_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/spell_power_cost_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(spell_power_cost_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME gilneas_stagecoach_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/gilneas_stagecoach_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(gilneas_stagecoach_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME vehicle_condition_registry_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/vehicle_condition_registry_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME movement_path_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/movement_path_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(movement_path_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME navigation_recovery_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/navigation_recovery_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(navigation_recovery_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME battleground_test_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_test_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_test_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME combat_removal_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/combat_removal_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(combat_removal_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME battleground_group_lifecycle_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_group_lifecycle_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_group_lifecycle_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME battleground_starting_area_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_starting_area_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_starting_area_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME playerbot_bg_bracket_distribution_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/playerbot_bg_bracket_distribution_regression.py ${LOA_SOURCE_DIR})
add_test(NAME battleground_resurrection_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_resurrection_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_resurrection_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME path_query_budget_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/path_query_budget_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(path_query_budget_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME configuration_contract_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/configuration_contract_regression.py ${LOA_SOURCE_DIR})
add_test(NAME botlife_scaffold_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_scaffold_regression.py ${LOA_SOURCE_DIR})
add_test(NAME botlife_travel_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_travel_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_travel_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")

add_executable(botlife_lifecycle_regression botlife_lifecycle_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLife.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeDeathRecovery.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeActivity.cpp)
target_include_directories(botlife_lifecycle_regression PRIVATE
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_test_support
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src
  ${LOA_SOURCE_DIR}/modules/mod_playerbots/src/AI)
target_compile_options(botlife_lifecycle_regression PRIVATE
  -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_lifecycle_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_lifecycle_regression COMMAND botlife_lifecycle_regression)
set_tests_properties(botlife_lifecycle_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")

add_executable(botlife_quest_plan_regression botlife_quest_plan_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeQuestPlan.cpp)
target_include_directories(botlife_quest_plan_regression PRIVATE ${LOA_SOURCE_DIR}/modules/mod_botlife/src)
target_compile_options(botlife_quest_plan_regression PRIVATE
  -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_quest_plan_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_quest_plan_regression COMMAND botlife_quest_plan_regression)
set_tests_properties(botlife_quest_plan_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_quest_native_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_native_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_quest_native_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_quest_acquire_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_acquire_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_quest_acquire_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_quest_run_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_run_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_quest_run_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_quest_group_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_group_regression.py ${LOA_SOURCE_DIR})
add_test(NAME botlife_quest_dependencies_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_dependencies_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_quest_dependencies_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME botlife_preparation_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_preparation_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_preparation_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_abilities_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_abilities_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_abilities_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME shaman_native_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/shaman_native_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(shaman_native_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_provisioning_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_provisioning_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_provisioning_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
