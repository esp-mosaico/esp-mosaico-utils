idf_component_register(SRCS "app_phone.cpp" INCLUDE_DIRS "include"
    PRIV_REQUIRES esp_mosaico_settings_web esp_mosaico_battery_guard esp_mosaico_app_recovery
                  esp_wifi esp_event esp_netif esp_hw_support esp_timer freertos mbedtls nvs_flash lvgl)
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    idf_component_get_property(web_dir esp_mosaico_settings_web COMPONENT_DIR)
    include("${web_dir}/page.cmake")
    mosaico_setup_page(${COMPONENT_LIB} "${CMAKE_CURRENT_LIST_DIR}/profile.js" phone_page)
endif()
