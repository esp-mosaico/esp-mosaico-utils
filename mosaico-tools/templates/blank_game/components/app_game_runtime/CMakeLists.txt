idf_component_register(SRCS "app_game_runtime.c"
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS "private"
    REQUIRES examples_common
    PRIV_REQUIRES esp_board_manager esp-mosaico-bsp esp_mosaico_battery_guard esp_mosaico_app_recovery app_game raylib-lite-engine)
target_compile_definitions(${COMPONENT_LIB} PRIVATE RAYLIB_LITE_GAME_NATIVE=1)
