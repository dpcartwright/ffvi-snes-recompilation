/* Headless replacements for symbols the framework's desktop host normally provides
 * (modelled on snesrecomp cosim/harness_glue.c). Single-threaded, no audio device, no window. */
#include <stdio.h>
#include <stdlib.h>
#include "types.h"

void RtlApuLock(void) {}
void RtlApuUnlock(void) {}
int g_ws_extra = 0;                      /* headless = authentic 4:3 */

void NORETURN Die(const char *error)
{
    fprintf(stderr, "ff3-headless FATAL: %s\n", error ? error : "(null)");
    exit(1);
}
