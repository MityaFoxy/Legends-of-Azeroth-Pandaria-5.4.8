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
find_package(OpenSSL REQUIRED)
add_executable(bignumber_ownership_regression bignumber_ownership_regression.cpp)
target_include_directories(bignumber_ownership_regression PRIVATE ${LOA_SOURCE_DIR}/src/common)
target_link_libraries(bignumber_ownership_regression PRIVATE OpenSSL::Crypto)
target_compile_options(bignumber_ownership_regression PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer)
target_link_options(bignumber_ownership_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME bignumber_ownership_regression COMMAND bignumber_ownership_regression)
find_package(ZLIB REQUIRED)
add_library(zlib ALIAS ZLIB::ZLIB)
add_subdirectory(${LOA_SOURCE_DIR}/dep/g3dlite g3dlite)
target_compile_options(g3dlib PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer)
add_executable(g3d_allocator_regression g3d_allocator_regression.cpp)
target_link_libraries(g3d_allocator_regression PRIVATE g3dlib ${CMAKE_DL_LIBS})
target_compile_options(g3d_allocator_regression PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer)
target_link_options(g3d_allocator_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME g3d_allocator_regression COMMAND g3d_allocator_regression)
add_test(NAME sanitizer_regression COMMAND sanitizer_regression)
set_tests_properties(sanitizer_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME eluna_mail_menu_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/eluna_mail_menu_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME eluna_null_summon_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/eluna_null_summon_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(eluna_null_summon_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME quest_reward_eligibility_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_reward_eligibility_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(quest_reward_eligibility_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME quest_reward_currency_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_reward_currency_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(quest_reward_currency_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME quest_reward_callbacks_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_reward_callbacks_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(quest_reward_callbacks_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME eluna_timer_cleanup_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/eluna_timer_cleanup_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(eluna_timer_cleanup_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME quest_accept_dispatch_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_accept_dispatch_regression.py ${LOA_SOURCE_DIR})
add_test(NAME action_execution_trace_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/action_execution_trace_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(action_execution_trace_regression PROPERTIES LABELS "class-ai;diagnostics" TIMEOUT 600)
add_test(NAME refusal_diagnostics_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/refusal_diagnostics_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(refusal_diagnostics_regression PROPERTIES LABELS "class-ai;diagnostics" TIMEOUT 600)
add_test(NAME playerbot_failed_audit_regression COMMAND ${Python3_EXECUTABLE}
  ${LOA_SOURCE_DIR}/contrib/tests/playerbot_failed_audit_regression.py)
set_tests_properties(playerbot_failed_audit_regression PROPERTIES LABELS "class-ai;diagnostics" TIMEOUT 60)
add_test(NAME heroic_leap_landing_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/heroic_leap_landing_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME earth_elemental_threat_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/earth_elemental_threat_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME playerbot_gearscore_slots_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/playerbot_gearscore_slots_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(playerbot_gearscore_slots_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME bg_test_roster_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/bg_test_roster_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME battleground_list_packet_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_list_packet_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME condition_loader_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/condition_loader_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME condition_sai_phase_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/condition_sai_phase_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(condition_sai_phase_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME condition_source_logging_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/condition_source_logging_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(condition_source_logging_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME quest_world_object_visibility_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_world_object_visibility_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(quest_world_object_visibility_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME smartai_stored_events_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/smartai_stored_events_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(smartai_stored_events_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME spirit_of_redemption_aura_loop_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/spirit_of_redemption_aura_loop_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(spirit_of_redemption_aura_loop_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME ubrs_rune_creature_list_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/ubrs_rune_creature_list_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(ubrs_rune_creature_list_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME spawn_phase_group_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/spawn_phase_group_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(spawn_phase_group_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME combat_reference_symmetry_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/combat_reference_symmetry_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(combat_reference_symmetry_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME time_sync_local_bot_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/time_sync_local_bot_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(time_sync_local_bot_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME srp6_padding_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/srp6_padding_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(srp6_padding_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME monster_objective_counter_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/monster_objective_counter_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(monster_objective_counter_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME soul_harvest_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/soul_harvest_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME soul_harvest_dispatch_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/soul_harvest_dispatch_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(soul_harvest_dispatch_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
set_tests_properties(soul_harvest_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME gps_names_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/gps_names_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(gps_names_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME addon_aura_filter_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/addon_aura_filter_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(addon_aura_filter_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME item_link_suffix_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/item_link_suffix_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(item_link_suffix_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME quest_explore_restore_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_explore_restore_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(quest_explore_restore_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME area_trigger_entry_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/area_trigger_entry_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME area_trigger_pvp_entry_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/area_trigger_pvp_entry_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(area_trigger_pvp_entry_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
set_tests_properties(area_trigger_entry_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME pet_revive_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/pet_revive_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(pet_revive_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME elevator_follower_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/elevator_follower_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(elevator_follower_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME player_level_cap_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/player_level_cap_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME spell_storage_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/spell_storage_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME bg_native_path_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/bg_native_path_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME resurrection_waterwalk_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/resurrection_waterwalk_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
add_test(NAME specialization_packet_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/specialization_packet_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME packet_split_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/packet_split_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(packet_split_regression PROPERTIES LABELS "upstream;packets" TIMEOUT 180)
add_test(NAME quest_breadcrumb_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/quest_breadcrumb_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(quest_breadcrumb_regression PROPERTIES LABELS "upstream;quests" TIMEOUT 180)
add_test(NAME lfg_continuation_guard_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/lfg_continuation_guard_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(lfg_continuation_guard_regression PROPERTIES LABELS "upstream;lfg" TIMEOUT 180)
add_test(NAME group_invite_cleanup_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/group_invite_cleanup_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(group_invite_cleanup_regression PROPERTIES LABELS "upstream;groups" TIMEOUT 180)
add_test(NAME upstream_stabilization_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/upstream_stabilization_regression.py ${LOA_SOURCE_DIR})
set_tests_properties(upstream_stabilization_regression PROPERTIES LABELS "upstream;smartai;playerbots" TIMEOUT 120)
add_test(NAME playerbot_party_backport_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/playerbot_party_backport_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME playerbot_factory_cache_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/playerbot_factory_cache_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(playerbot_factory_cache_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME playerbot_cast_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/playerbot_cast_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(playerbot_cast_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME action_factory_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/action_factory_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
add_test(NAME combat_formation_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/combat_formation_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME untargetable_attacker_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/untargetable_attacker_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME oil_action_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/oil_action_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME mana_potion_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/mana_potion_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME database_shutdown_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/database_shutdown_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME offline_session_shutdown_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/offline_session_shutdown_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(offline_session_shutdown_regression PROPERTIES LABELS "sessions;shutdown" TIMEOUT 60
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME stay_line_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/stay_line_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(action_factory_regression combat_formation_regression untargetable_attacker_regression oil_action_regression stay_line_regression mana_potion_regression database_shutdown_regression PROPERTIES
  LABELS "class-ai" TIMEOUT 600
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME rogue_ai_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/rogue_ai_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
add_test(NAME druid_ai_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/druid_ai_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(druid_ai_regression PROPERTIES LABELS "druid;class-ai" TIMEOUT 600)
add_test(NAME druid_control_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/druid_control_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(druid_control_regression PROPERTIES LABELS "druid;class-ai" TIMEOUT 600)
add_test(NAME druid_group_role_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/druid_group_role_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(druid_group_role_regression PROPERTIES LABELS "druid;class-ai;battleground" TIMEOUT 600)
add_test(NAME discipline_priest_combat_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/discipline_priest_combat_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(discipline_priest_combat_regression PROPERTIES LABELS "class-ai"
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME dispel_filter_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/dispel_filter_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(dispel_filter_regression PROPERTIES LABELS "druid;class-ai;dispel" TIMEOUT 120)
set_tests_properties(rogue_ai_regression playerbot_cast_regression
  playerbot_party_backport_regression playerbot_factory_cache_regression
  PROPERTIES LABELS "rogue;class-ai" TIMEOUT 600)
add_test(NAME hunter_pet_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/hunter_pet_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(hunter_pet_regression PROPERTIES LABELS "hunter;class-ai" TIMEOUT 600)
add_test(NAME hunter_pet_trigger_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/hunter_pet_trigger_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(hunter_pet_trigger_regression PROPERTIES LABELS "hunter;class-ai" TIMEOUT 600
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME pet_state_value_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/pet_state_value_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(pet_state_value_regression PROPERTIES LABELS "class-ai" TIMEOUT 600
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME hunter_pet_recovery_regression COMMAND ${Python3_EXECUTABLE}
  ${LOA_SOURCE_DIR}/contrib/tests/hunter_pet_recovery_regression.py)
set_tests_properties(hunter_pet_recovery_regression PROPERTIES LABELS "hunter;class-ai" TIMEOUT 60)
add_test(NAME playerbot_multilevel_soak_regression COMMAND ${Python3_EXECUTABLE}
  ${LOA_SOURCE_DIR}/contrib/tests/playerbot_multilevel_soak_regression.py)
set_tests_properties(playerbot_multilevel_soak_regression PROPERTIES LABELS "soak" TIMEOUT 60)
add_test(NAME hunter_rotation_audit_regression COMMAND ${Python3_EXECUTABLE}
  ${LOA_SOURCE_DIR}/contrib/tests/hunter_rotation_audit_regression.py)
set_tests_properties(hunter_rotation_audit_regression PROPERTIES LABELS "hunter;soak" TIMEOUT 60)
add_test(NAME tank_equipment_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/tank_equipment_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(tank_equipment_regression PROPERTIES LABELS "class-ai" TIMEOUT 600
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_executable(botlife_defeat_regression botlife_defeat_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeDefeatPolicy.cpp)
target_include_directories(botlife_defeat_regression PRIVATE ${LOA_SOURCE_DIR}/modules/mod_botlife/src)
target_compile_options(botlife_defeat_regression PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_defeat_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_defeat_regression COMMAND botlife_defeat_regression)
set_tests_properties(botlife_defeat_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_defeat_adapter_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_defeat_adapter_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_defeat_adapter_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME lifecycle_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/lifecycle_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(lifecycle_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME leak_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/leak_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME instance_save_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/instance_save_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
# The test builds its own local debug information. Keep symbolization local:
# remote debuginfod failures must not crash llvm-symbolizer during mutations.
set_tests_properties(instance_save_regression PROPERTIES ENVIRONMENT "DEBUGINFOD_URLS=")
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
add_test(NAME botlife_schedule_smoke_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_schedule_smoke_regression.py ${LOA_SOURCE_DIR})
add_test(NAME bot_behavior_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/bot_behavior_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(bot_behavior_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME map_script_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/map_script_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(map_script_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME script_command_ownership_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/script_command_ownership_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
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
add_test(NAME tank_face_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/tank_face_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(tank_face_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME navigation_recovery_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/navigation_recovery_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(navigation_recovery_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME battleground_test_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_test_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_test_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME bg_resurrection_telemetry_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/bg_resurrection_telemetry_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME playerbot_liquid_audit_regression COMMAND ${Python3_EXECUTABLE}
  ${LOA_SOURCE_DIR}/contrib/tests/playerbot_liquid_audit_regression.py)
set_tests_properties(playerbot_liquid_audit_regression PROPERTIES LABELS "battleground;soak" TIMEOUT 60)
add_test(NAME bg_graveyard_recovery_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/bg_graveyard_recovery_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
add_test(NAME combat_removal_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/combat_removal_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(combat_removal_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME battleground_group_lifecycle_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_group_lifecycle_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_group_lifecycle_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME battleground_starting_area_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_starting_area_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(battleground_starting_area_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME pandaren_faction_transfer_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/pandaren_faction_transfer_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(pandaren_faction_transfer_regression PROPERTIES LABELS "playerbots;starting-area" TIMEOUT 600
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME playerbot_bg_bracket_distribution_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/playerbot_bg_bracket_distribution_regression.py ${LOA_SOURCE_DIR})
add_test(NAME battleground_resurrection_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/battleground_resurrection_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
set_tests_properties(battleground_resurrection_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME ab_resilient_victory_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/ab_resilient_victory_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER} --verify-mutations)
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
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeConfig.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeDeathRecovery.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeActivity.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeSchedule.cpp)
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

add_executable(botlife_schedule_regression botlife_schedule_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeSchedule.cpp)
target_include_directories(botlife_schedule_regression PRIVATE ${LOA_SOURCE_DIR}/modules/mod_botlife/src)
target_compile_options(botlife_schedule_regression PRIVATE
  -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_schedule_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_schedule_regression COMMAND botlife_schedule_regression)
set_tests_properties(botlife_schedule_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")

add_executable(botlife_quest_selection_regression botlife_quest_selection_regression.cpp
  ${LOA_SOURCE_DIR}/modules/mod_botlife/src/BotLifeQuestSelection.cpp)
target_include_directories(botlife_quest_selection_regression PRIVATE ${LOA_SOURCE_DIR}/modules/mod_botlife/src)
target_compile_options(botlife_quest_selection_regression PRIVATE
  -fsanitize=address,undefined -fno-omit-frame-pointer -UNDEBUG)
target_link_options(botlife_quest_selection_regression PRIVATE -fsanitize=address,undefined)
add_test(NAME botlife_quest_selection_regression COMMAND botlife_quest_selection_regression)
set_tests_properties(botlife_quest_selection_regression PROPERTIES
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
add_test(NAME botlife_quest_loot_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_loot_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
add_test(NAME botlife_quest_object_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_object_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_quest_object_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
set_tests_properties(botlife_quest_loot_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
set_tests_properties(botlife_quest_run_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME botlife_quest_group_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_group_regression.py ${LOA_SOURCE_DIR})
add_test(NAME botlife_quest_dependencies_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_quest_dependencies_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_quest_dependencies_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME botlife_queue_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/botlife_queue_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(botlife_queue_regression PROPERTIES
  ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1" TIMEOUT 120)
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
add_test(NAME area_trigger_credit_once_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/area_trigger_credit_once_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(area_trigger_credit_once_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1")
add_test(NAME dying_creature_visibility_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/dying_creature_visibility_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(dying_creature_visibility_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME smartai_process_event_break_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/smartai_process_event_break_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(smartai_process_event_break_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME pool_gameobject_duplicate_spawn_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/pool_gameobject_duplicate_spawn_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(pool_gameobject_duplicate_spawn_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
add_test(NAME packed_spline_bounds_regression COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/packed_spline_bounds_regression.py ${LOA_SOURCE_DIR} ${CMAKE_CXX_COMPILER})
set_tests_properties(packed_spline_bounds_regression PROPERTIES ENVIRONMENT "UBSAN_OPTIONS=halt_on_error=1;ASAN_OPTIONS=halt_on_error=1:detect_leaks=1")
