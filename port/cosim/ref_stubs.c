/* Co-sim B side (interp816 reference) link stubs. DEV/DIAGNOSTICS ONLY.
 * The framework's ref source list predates these host-side hooks, which device code now calls:
 *  - snes_fast_cpu_*: bookkeeping for the A-side host's fast-CPU acceleration window
 *    (beam_frame_driver.c); it never changes device state, and the reference never accelerates.
 */
struct SnesHdFrame;
void snes_fast_cpu_note_apu_io(void) {}
void snes_fast_cpu_reset_apu_holdoff(void) {}
/*  - g_interp_apu_driving: owned by common_rtl.c in the A side (default 0); the reference has
 *    no recomp runtime, so it keeps the same default.
 */
#include <stdbool.h>
#include <stdint.h>
int g_interp_apu_driving = 0;
