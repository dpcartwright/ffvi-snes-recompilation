cmake_minimum_required(VERSION 3.20)
project(FinalFantasyIiiSNESRecomp C CXX)

set(CMAKE_C_STANDARD 11)

# Compile cache. The generated tree is 657 MB over 403 .c files and one analysis directive perturbs a
# handful of them, so a full rebuild per experiment (~8 min) was the bottleneck (docs/status/
# 2026-12-05-capture-dispatch.md). Absent ccache this is inert, so CI images need not carry it.
find_program(CCACHE_PROGRAM ccache HINTS "$ENV{HOME}/.local/bin" /usr/bin)
if(CCACHE_PROGRAM)
    set(CMAKE_C_COMPILER_LAUNCHER "${CCACHE_PROGRAM}")
    set(CMAKE_CXX_COMPILER_LAUNCHER "${CCACHE_PROGRAM}")
endif()

# Release pin for lobby matching. Release builds stamp the VERSION file so two
# peers can prove they are the same build; everything else stamps "dev".
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/VERSION" _GAME_VER_RAW)
string(STRIP "${_GAME_VER_RAW}" GAME_RELEASE_VERSION)
set(SNESRECOMP_BUILD_VERSION "" CACHE STRING
    "Lobby release pin (empty = Release uses VERSION, else dev)")
if(SNESRECOMP_BUILD_VERSION STREQUAL "")
    get_property(_is_multi GLOBAL PROPERTY GENERATOR_IS_MULTI_CONFIG)
    if(_is_multi)
        set(SNESRECOMP_BUILD_VERSION "$<IF:$<CONFIG:Release>,${GAME_RELEASE_VERSION},dev>")
    elseif(CMAKE_BUILD_TYPE STREQUAL "Release")
        set(SNESRECOMP_BUILD_VERSION "${GAME_RELEASE_VERSION}")
    else()
        set(SNESRECOMP_BUILD_VERSION "dev")
    endif()
endif()

set(SNESRECOMP_ROOT "${CMAKE_SOURCE_DIR}/snesrecomp" CACHE PATH
    "Path to the snesrecomp checkout used by this game")
if(NOT EXISTS "${SNESRECOMP_ROOT}/runner/runner.cmake")
    message(FATAL_ERROR
        "snesrecomp is missing at ${SNESRECOMP_ROOT}.\n"
        "Run tools/fetch-sources.sh --oracle-skip from the repository root.")
endif()
# Mod packages are part of every project, not an option. The launcher's Mods
# page, the .snesmod loader, the trusted-plugin registry and netplay's mod-set
# gate all hang off this one switch; a build without it cannot exchange mods
# with a peer that has them, and the framework says so at every lobby init.
# Must precede the include: runner.cmake reads it to add the loader sources.
set(SNESRECOMP_ENABLE_MODS ON CACHE BOOL
    "Mod package loader + trusted plugins (required for every title)" FORCE)
include(${SNESRECOMP_ROOT}/runner/runner.cmake)

# FF3_HEADLESS_ONLY skips the desktop executable (window, OpenGL, audio, launcher): used for the
# Emscripten/ARM64 hash builds of ff3_headless, which have no desktop stack. Off by default.
option(FF3_HEADLESS_ONLY "Configure only the headless driver (no desktop executable)" OFF)
if(NOT FF3_HEADLESS_ONLY)
add_executable(FinalFantasyIiiSNESRecomp
    ${SNESRECOMP_RUNNER_SOURCES}
    src/main.c
    src/host_contract.c
    src/game_rtl.c
    src/ff-edition.c
    headless/ff_boot.c
    src/customization.c
    src/gen_stubs.c
)

# ROM identity. rom_identity.txt is the one place the digests live: the build
# turns it into snesrecomp_rom_identity.h (SNESRECOMP_ROM_EXPECTED_SHA256 and
# friends) for src/main.c, and tools/regen.sh, scripts/package_release.sh and
# the release workflow read the same file. A revision bump is one edit there.
snesrecomp_rom_identity(FinalFantasyIiiSNESRecomp ${CMAKE_SOURCE_DIR}/rom_identity.txt)

# Generated recompiler output. Not committed: it is derived from a copyrighted
# ROM, so every developer regenerates it locally from their own copy -- and a
# release does not ship it either. With -DSNESRECOMP_SETUP_HOST=ON and an empty
# src/gen/, this builds the SETUP HOST instead: the same executable minus the
# recompiled code, whose only path is the launcher's Generate & rebuild wizard.
# That is what release zips contain; the player's machine produces the
# playable binary from their own ROM. Without the option an empty src/gen/ is
# still a hard error (the framework owns the message).
snesrecomp_target_generated_code(FinalFantasyIiiSNESRecomp ${CMAKE_SOURCE_DIR}/src/gen)

# The Enhanced edition's program module (ADR 0002, ADR 0032): the SNES Advance
# hack's generated tree, linked beside Vanilla's as a second module and selected
# at boot. OPTIONAL: a build without the tree works and the runtime then reports
# the module absent, instead of the configure failing. Generate it from the
# patched image with `v2_emit ... --module-id enhanced --module-prefix enh
# --no-link-closure-check` into src/gen-enhanced; the prefix gives it its own
# module_namespace.h so its symbols do not collide with Vanilla's.
snesrecomp_target_program_module(FinalFantasyIiiSNESRecomp ${CMAKE_SOURCE_DIR}/src/gen-enhanced OPTIONAL)

# The mod catalog. This names WHERE the packages are; the framework owns the
# layout they are staged into beside the executable, and stages them on every
# build OF THE EXECUTABLE -- including the launcher's own Generate & rebuild on
# a player's machine, which builds only this target and would skip a sibling
# ALL target. mods/preloaded/packages/ holds reviewed, default-disabled
# packages; players install .snesmod archives through the launcher.
# snesrecomp/docs/MOD_PACKAGES.md.
#
# It used to be `snesrecomp_target_stage_dir(... ${CMAKE_SOURCE_DIR}/mods mods)`
# -- the destination spelled per title, which is how three ports in the same
# workspace ended up shipping an empty Mods page and nothing said so. Declaring
# it is now also enforced: a project with packages that never calls this fails
# to configure.
snesrecomp_target_mod_catalog(FinalFantasyIiiSNESRecomp ${CMAKE_SOURCE_DIR}/mods/preloaded)
# Any other directory the game reads exe-relative (a translations/ table, ...)
# is staged with snesrecomp_target_stage_dir, never with a separate ALL target.

target_include_directories(FinalFantasyIiiSNESRecomp PRIVATE
    ${SNESRECOMP_RUNNER_INCLUDE_DIRS}
    # common_rtl.c includes "config.h": the desktop key-map / Config contract
    # the framework host supplies (snesrecomp_target_desktop_host below).
    ${SNESRECOMP_ROOT}/runner/src/desktop
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_SOURCE_DIR}/recomp
)
target_link_libraries(FinalFantasyIiiSNESRecomp PRIVATE ${SNESRECOMP_RUNNER_LIBRARIES})
target_compile_definitions(FinalFantasyIiiSNESRecomp PRIVATE
    SNES_GAME_VERSION="${SNESRECOMP_BUILD_VERSION}"
    SNES_GAME_TITLE="Final Fantasy III"
)
snesrecomp_target_sdl(FinalFantasyIiiSNESRecomp)

# The desktop host: launcher flow, ROM resolution, config.ini + [KeyMap],
# window + SDL/OpenGL presenters, audio, gamepads, the save-state browser and
# rewind filmstrip, the pacing clock, crash handlers and the post-mortem
# report. src/main.c is the shim that names this title and supplies its
# hooks; the host is the framework's and improves on a submodule pull.
# Add TIER2 once this port reads the interpreter-gap manifest after each run.
snesrecomp_target_desktop_host(FinalFantasyIiiSNESRecomp)
# rom.cfg (the ROM the wizard set this project up from; git-ignored) is
# staged beside the executable when none is there yet, so the first launch
# opens on that dump rather than asking for one.
snesrecomp_target_rom_cache(FinalFantasyIiiSNESRecomp)
endif()  # NOT FF3_HEADLESS_ONLY

# No GUI launcher: this project was scaffolded with --no-recomp-ui.
# Add the submodule and re-run this block to get one:
#   git submodule add https://github.com/mstan/recomp-ui.git recomp-ui
#   set(RECOMP_UI_ROOT "${CMAKE_SOURCE_DIR}/recomp-ui" CACHE PATH "" FORCE)
#   include(${RECOMP_UI_ROOT}/recomp_ui.cmake)
#   recomp_target_launcher_ui(FinalFantasyIiiSNESRecomp CONSOLE snes)

# Netplay is not built into this target.
# No multitap: two seats, one controller per port.

# Phase 5: deterministic headless driver (no window/audio/threads) for cross-architecture hash
# comparison -- native, ARM64 and Emscripten builds of the SAME translation units. Opt-in so the
# desktop build does not compile the runtime twice:  cmake -DFF3_HEADLESS=ON ...
option(FF3_HEADLESS "Build the headless hash driver (ff3_headless)" OFF)
if(FF3_HEADLESS)
    add_executable(ff3_headless
        ${SNESRECOMP_RUNNER_SOURCES}
        headless/ff3_headless.c
        headless/headless_glue.c
        headless/ff_boot.c
        src/host_contract.c
        src/game_rtl.c
        src/ff-edition.c
        src/customization.c
        src/gen_stubs.c
    )
    snesrecomp_target_generated_code(ff3_headless ${CMAKE_SOURCE_DIR}/src/gen)
    target_include_directories(ff3_headless PRIVATE
        ${SNESRECOMP_RUNNER_INCLUDE_DIRS}
        ${SNESRECOMP_ROOT}/runner/src/desktop
        ${CMAKE_SOURCE_DIR}/src
        ${CMAKE_SOURCE_DIR}/recomp
    )
    # The identity header that ff-edition.c reads; the desktop target binds it
    # above, and this target must too or the macro is simply not on the path.
    #
    # ADR 0032: the Enhanced edition's generated module (the prefixed tree in
    # src/gen-enhanced), optional. The framework's snesrecomp_target_program_module
    # helper adds the whole prefixed tree -- every bank_*.c, dispatch_v2.c,
    # module_v2.c, module_namespace.h -- with a single source-glob. That call
    # sits here in the headless block too (it was placed after the generated-code
    # call); the ONLY reason this target could come up with no enhanced module is
    # src/gen-enhanced being empty. In that case the helper skips the tree with
    # "program module ... not generated; skipped" and Enhanced stays unlinked,
    # exactly as it should. When the tree is present the module self-registers
    # via its namespaced constructor and find("enhanced") succeeds with no
    # extra link flags.
    snesrecomp_target_program_module(ff3_headless ${CMAKE_SOURCE_DIR}/src/gen-enhanced OPTIONAL)
    snesrecomp_rom_identity(ff3_headless ${CMAKE_SOURCE_DIR}/rom_identity.txt)
    target_link_libraries(ff3_headless PRIVATE ${SNESRECOMP_RUNNER_LIBRARIES})
    target_compile_definitions(ff3_headless PRIVATE SNES_GAME_TITLE="Final Fantasy III")
    snesrecomp_target_sdl(ff3_headless)   # headers/types only; the driver never initialises SDL
    # Bit-identical across compilers: clang (Emscripten) would otherwise contract a*b+c into an FMA
    # where gcc does not (found by a browser build of the same rasterizer).
    target_compile_options(ff3_headless PRIVATE -ffp-contract=off)
    if(EMSCRIPTEN)
        target_link_options(ff3_headless PRIVATE -sNODERAWFS=1 -sALLOW_MEMORY_GROWTH=1
                            -sSTACK_SIZE=8MB -sEXIT_RUNTIME=1)
    endif()
endif()
