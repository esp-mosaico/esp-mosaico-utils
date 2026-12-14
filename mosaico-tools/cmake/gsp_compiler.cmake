# Follow the ESP-GSP project marker convention; use the product marker before
# Component Manager has installed a matching component for a fresh build.
if(NOT MOSAICO_GSPC_VERSION)
    set(_mosaico_default_marker "${CMAKE_CURRENT_LIST_DIR}/../.gspc_version")
    set(_mosaico_toolchain_file "${CMAKE_CURRENT_LIST_DIR}/../gsp-toolchain.json")
    set(_mosaico_project_marker "${CMAKE_SOURCE_DIR}/.gspc_version")
    set(_mosaico_component "${CMAKE_SOURCE_DIR}/managed_components/espressif__esp-gsp")
    set(_mosaico_selected_version "")

    if(EXISTS "${_mosaico_project_marker}")
        file(READ "${_mosaico_project_marker}" _mosaico_selected_version)
        string(STRIP "${_mosaico_selected_version}" _mosaico_selected_version)
    endif()

    if(NOT _mosaico_selected_version AND
            EXISTS "${_mosaico_component}/.gspc_version" AND
            EXISTS "${_mosaico_component}/idf_component.yml")
        file(READ "${_mosaico_component}/idf_component.yml" _mosaico_component_manifest)
        file(READ "${_mosaico_toolchain_file}" _mosaico_toolchain)
        string(REGEX MATCH "\"sim\" *: *\"([^\"]+)\"" _sim_match "${_mosaico_toolchain}")
        set(_mosaico_component_version "${CMAKE_MATCH_1}")
        string(REGEX MATCH "(^|\n)version:[ \t]*[\"']?([^\"' \t\r\n]+)[\"']?" _ver_match "${_mosaico_component_manifest}")
        set(_mosaico_installed_version "${CMAKE_MATCH_2}")
        if(_sim_match AND _ver_match AND _mosaico_installed_version STREQUAL _mosaico_component_version)
            file(READ "${_mosaico_component}/.gspc_version" _mosaico_selected_version)
            string(STRIP "${_mosaico_selected_version}" _mosaico_selected_version)
        endif()
    endif()

    if(NOT _mosaico_selected_version)
        file(READ "${_mosaico_default_marker}" _mosaico_selected_version)
        string(STRIP "${_mosaico_selected_version}" _mosaico_selected_version)
    endif()

    set(MOSAICO_GSPC_VERSION "${_mosaico_selected_version}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${_mosaico_default_marker}"
        "${_mosaico_toolchain_file}"
        "${_mosaico_project_marker}"
        "${_mosaico_component}/idf_component.yml"
        "${_mosaico_component}/.gspc_version")
endif()
include("${CMAKE_CURRENT_LIST_DIR}/../../shared/gsp/compiler.cmake")
