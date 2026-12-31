idf_component_register(SRCS "battery_guard.c" "policy.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_common
    PRIV_REQUIRES esp-mosaico-bsp esp_driver_i2c esp_timer freertos log)
idf_component_optional_requires(PRIVATE espressif__tinyusb espressif__esp_tinyusb tinyusb esp_tinyusb)
if(CONFIG_ESP_IRIS_ENABLE)
    idf_component_optional_requires(PRIVATE esp_iris)
endif()
