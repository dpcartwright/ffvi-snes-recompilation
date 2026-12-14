# Co-simulation B side for Final Fantasy III: the framework's game-neutral interp816 reference
# (snesrecomp/cosim/ref_driver.c + the runner DEVICE sources), built on Linux.
# DEV/DIAGNOSTICS ONLY. The A side is the game itself configured with -DSNES_COSIM=ON
# (runner.cmake). Both sides compile the same device sources, so the state hashes compare
# directly. Mirrors the smw_cosim_ref block of snesrecomp/cosim/CMakeLists.txt, without the
# Windows paths or other titles' targets.
#
#   cmake -S port/cosim -B build/cosim-ref -DCMAKE_BUILD_TYPE=RelWithDebInfo
#   cmake --build build/cosim-ref
cmake_minimum_required(VERSION 3.16)
project(ff3_cosim_ref C)
set(CMAKE_C_STANDARD 11)

get_filename_component(SNESRECOMP_ROOT ${CMAKE_CURRENT_SOURCE_DIR}/../snesrecomp REALPATH)
set(RUNSNES ${SNESRECOMP_ROOT}/runner/src)

add_executable(ff3_cosim_ref
    ${SNESRECOMP_ROOT}/cosim/ref_driver.c
    ${RUNSNES}/cosim.c
    ${RUNSNES}/cosim_state.c
    ${RUNSNES}/audio_trace.c
    ${RUNSNES}/crc32.c
    ${RUNSNES}/sha256.c
    ${RUNSNES}/util.c
    ${RUNSNES}/snes/apu.c
    ${RUNSNES}/snes/cart.c
    ${RUNSNES}/snes/cx4.c
    ${RUNSNES}/snes/cpu.c
    ${RUNSNES}/snes/dma.c
    ${RUNSNES}/snes/dsp.c
    ${RUNSNES}/snes/dsp1.c
    ${RUNSNES}/snes/dsp1_hle.c
    ${RUNSNES}/snes/joypad.c
    ${RUNSNES}/snes/ppu.c
    ${RUNSNES}/snes/ppu_legacy.c
    ${RUNSNES}/snes/snes.c
    ${RUNSNES}/snes/snes_other.c
    ${RUNSNES}/snes/spc.c
    ${RUNSNES}/snes/superfx.c
    ${RUNSNES}/snes/ws_shadow.c
    ${RUNSNES}/snes/interp816.c
    ${RUNSNES}/snes/color_lut.c
    ${RUNSNES}/snes/sa1.c
    ${RUNSNES}/snes/sdd1.c
    ${RUNSNES}/snes/hd_jobs.c
    ${RUNSNES}/snes/tier2_capture.c
    ${CMAKE_CURRENT_SOURCE_DIR}/ref_stubs.c   # host-only hooks the device code calls
)
target_include_directories(ff3_cosim_ref PRIVATE ${RUNSNES} ${RUNSNES}/snes
    ${CMAKE_CURRENT_SOURCE_DIR}/.. ${CMAKE_CURRENT_SOURCE_DIR}/../src
    # runner/src/sha256.c includes <recomp_mod.h> (framework 81ee4c5c, "Reuse shared trace
    # lifecycle and portable hash services"). The framework's own cosim targets get this via
    # SNESRECOMP_RUNNER_INCLUDE_DIRS, a variable defined only inside the game's port project,
    # which this standalone project does not include -- so name the shared-cores header dir here.
    ${SNESRECOMP_ROOT}/external/shared-cores/recomp-mod-core/include)
target_compile_definitions(ff3_cosim_ref PRIVATE SNES_COSIM SNES_COSIM_REF SNESRECOMP_TRACE=0 SDL_MAIN_HANDLED)
target_compile_options(ff3_cosim_ref PRIVATE -w -Wno-implicit-function-declaration)
target_link_libraries(ff3_cosim_ref PRIVATE m)
