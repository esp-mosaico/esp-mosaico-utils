idf_component_register(SRCS "SoftAp.cpp" "Portal.cpp" "LanKey.cpp" INCLUDE_DIRS "include"
    REQUIRES esp_http_server esp_mosaico_settings
    PRIV_REQUIRES esp_wifi esp_netif esp_hw_support mbedtls lwip)
