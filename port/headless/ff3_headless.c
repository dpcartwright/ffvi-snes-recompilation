/*
 * ff3_headless.c -- deterministic headless driver for the Final Fantasy III port (Phase 5).
 *
 * The same translation units as the desktop host's simulation (runner sources + generated C +
 * src/game_rtl.c), with no window, audio device or threads. Built natively, for ARM64 and with
 * Emscripten, it prints per-checkpoint hashes so the architectures can be compared bit for bit
 * (docs/plan/phases.md 5.2b).
 *
 *   ff3_headless <rom.sfc> [frames=6600] [every=600] [input-file] [input-offset]
 *
 * The optional input arguments set FF3_INPUT_FILE / FF3_INPUT_OFFSET before the first frame (an
 * Emscripten build under Node does not inherit the host environment).
 *
 * Input: FF3_INPUT_FILE / FF3_INPUT_OFFSET (src/game_rtl.c), e.g. the TAS corpus. SRAM starts zeroed.
 * Output lines: `hash f=<frame> wram=<fnv1a64> fb=<fnv1a64>` and a final `done` line.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#include "common_rtl.h"
#include "common_cpu_infra.h"
#include "snes/snes.h"
#include "snes/ppu.h"
#include "game_rtl.h"
#include "ff-edition.h"

extern uint8 g_ram[];
extern int snes_frame_counter;
struct SpcPlayer *g_spc_player;          /* this title has no SPC player hook */

static uint8_t s_pixels[512 * 4 * 240];

static uint64_t fnv1a64(const uint8_t *p, size_t n)
{
    uint64_t h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 0x100000001b3ull; }
    return h;
}

static uint8_t *read_file(const char *path, uint32_t *size_out)
{
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = n > 0 ? (uint8_t *)malloc((size_t)n) : NULL;
    if (buf && fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); buf = NULL; }
    fclose(f);
    if (buf) *size_out = (uint32_t)n;
    return buf;
}

/* One-boot hook (ADR 0032): when the session's edition is not Vanilla, hand
 * the machine the edition's image instead of the launched cartridge, then
 * tear down and rebuild it before the first frame. `ff_prepare` consults the
 * fork's `snes_variant_prepare`, which selects the edition's generated module
 * and (through the image-source callback the port installed) its embedded
 * image. Vanilla takes the direct path and sees the framework's behavior
 * byte-for-byte; a Vanilla-only build never calls into this code at all. */
#include "ff_boot.h"

int main(int argc, char **argv)
{
    if (argc < 2) { fprintf(stderr, "usage: %s <rom.sfc> [frames] [every]\n", argv[0]); return 2; }
    const int frames = argc > 2 ? atoi(argv[2]) : 6600;
    const int every = argc > 3 ? atoi(argv[3]) : 600;
    if (argc > 4) setenv("FF3_INPUT_FILE", argv[4], 1);
    if (argc > 5) setenv("FF3_INPUT_OFFSET", argv[5], 1);
    uint32_t size = 0;
    uint8_t *rom = read_file(argv[1], &size);
    if (!rom) { fprintf(stderr, "ff3-headless: cannot read ROM %s\n", argv[1]); return 1; }

    RtlRegisterGame(&kGameInfo);
    const uint8_t *boot_image = rom;
    size_t boot_size = size;
    int boot_owned = 0;
    char berr[256] = "";
    if (!ff_prepare(rom, size, &boot_image, &boot_size, &boot_owned, berr, sizeof berr)) {
        fprintf(stderr, "ff3-headless: edition boot failed: %s\n", berr);
        /* Abort with a non-zero exit whenever the session's edition is not
         * Vanilla, so a failed Enhanced boot can never be answered by hashes
         * of the launched (vanilla) cartridge and read as agreement with an
         * Enhanced run. The Vanilla branch of ff_prepare() returns the launched
         * image untouched (ff_boot.c) and so never reaches this fallback: on a
         * Vanilla session the edition hook is inert and the launched ROM IS the
         * edition boot, which is why continuing here cannot harm a hash run. */
        if (ff_current_edition() != FF3_EDITION_VANILLA) return 3;
        boot_image = rom; boot_size = size; boot_owned = 0;
    }
    Snes *snes = SnesInit(boot_image, (int)boot_size);
    if (!snes) { fprintf(stderr, "ff3-headless: SnesInit failed\n"); return 1; }
    if (boot_owned) free((void *)boot_image);
    { extern Ppu *g_ppu; if (g_ppu) PpuBeginDrawing(g_ppu, s_pixels, 256 * 4, 0);
      else fprintf(stderr, "ff3-headless: WARNING no PPU: framebuffer hashes are all-zero, not the frame contents\n"); }

    for (int f = 1; f <= frames; f++) {
        RtlRunFrame(0);
        if (kGameInfo.draw_ppu_frame) kGameInfo.draw_ppu_frame();
        if (f % every == 0)
            printf("hash f=%d wram=%016llx fb=%016llx\n", f,
                   (unsigned long long)fnv1a64(g_ram, 0x20000),
                   (unsigned long long)fnv1a64(s_pixels, 256 * 4 * 224));
    }
    printf("done frames=%d\n", frames);
    return 0;
}
