# Included through CMAKE_PROJECT_TOP_LEVEL_INCLUDES by the private distribution build.
function(nxemup_enable_pgo)
    if(NOT MSVC OR NOT TARGET nxemu)
        message(FATAL_ERROR "NXEmu+ PGO expects the MSVC nxemu executable")
    endif()

    set(profile "$ENV{NXEMUP_PGO_PROFILE}")
    set(mode "$ENV{NXEMUP_PGO_MODE}")
    if(profile STREQUAL "" OR NOT mode MATCHES "^(GENPROFILE|USEPROFILE)$")
        message(FATAL_ERROR "A valid NXEmu+ PGO phase and profile path are required")
    endif()

    target_compile_options(nxemu PRIVATE "$<$<CONFIG:Release>:/GL>")
    target_link_options(nxemu PRIVATE "$<$<CONFIG:Release>:/LTCG>"
        "$<$<CONFIG:Release>:/${mode}:PGD=${profile}>")
endfunction()

cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL nxemup_enable_pgo)
