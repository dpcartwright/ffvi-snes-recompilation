/*
 * Final Fantasy III — per-game runtime glue.
 *
 * THIS FILE IS THE PORT. Everything else the scaffold produced is layout,
 * build wiring, and packaging; this is where the actual work happens.
 *
 * The framework does not, and cannot, drive an arbitrary SNES game on its
 * own. Two responsibilities always land on the game host:
 *
 *   1. Deciding what "one frame" means for THIS title, and returning from
 *      run_frame() at that boundary. A real ROM's reset vector never
 *      returns — it enters a main loop that waits on vblank — so somebody
 *      has to choose the yield point.
 *   2. Delivering NMI/IRQ at the hardware edge (see
 *      snesrecomp/docs/FRAME_MODEL_HOSTS.md).
 *
 * A new port starts on the framework's beam-aligned driver
 * (runner/src/beam_frame_driver.h): one frame is one PPU field, cut at the
 * beam's vblank edge; interrupts -- raster splits and a coprocessor's IRQ
 * line -- are taken where the beam latches them; parked time still runs the
 * beam, APU and coprocessors; and the field is rasterized from the raster
 * journal with real HDMA. It is the framework's, so a fix to it reaches this
 * port on a submodule pull.
 *
 * This file used to hold its own copy of a simpler driver: frames measured
 * from wherever the CPU last stopped, NMI delivered at an arbitrary beam
 * position, the field drawn with end-of-frame register state. A game that
 * uploads in vblank between INIDISP=$80 and $0F flickered black, and one
 * that chains raster splits fell apart. Replace these calls only for what
 * the driver does not do; MetalWarriorsSNESRecomp's src/mw_rtl.c and
 * GundamWingEndlessDuelSNESRecomp's src/game_rtl.c are developed examples of
 * title-specific drivers.
 */

#include "game_rtl.h"

#include "beam_frame_driver.h"
#include "content_variant.h"
#include "customization.h"
#include <stdbool.h>
void snes_set_rdnmi_survives_nmi_handler(bool enabled);   /* runner/src/snes/snes.h */
bool interp_bridge_set_idle_poll(uint32_t pc24);          /* runner/src/snes/interp_bridge.h */

/* Diagnostic (off by default): FF3_PCLOG=<first_frame> logs the interpreter's current PC and the
 * CPU program bank at the end of every frame from that frame on, to stderr. Used to locate wait
 * loops (docs/status). No effect on emulation. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cpu_state.h"
#include "snes/snes.h"
extern uint32_t g_interp816_cur_pc;
extern int snes_frame_counter;
extern uint64_t interp816_insns_total(void);
extern uint64_t interp816_cycles_total(void);

/* Diagnostic (off by default): FF3_INTERP_STATS=1 prints, at exit (and every N frames with
 * FF3_INTERP_STATS=N > 1), how much guest execution ran in the interpreter rather than as native
 * AOT code: interpreted instructions, interpreted CPU cycles and their share of all CPU cycles.
 * Phase 3 exit requires this share to be zero over the replay corpus (ADR 0001). */
static void ff3_interp_stats(const char *when)
{
    uint64_t ic = interp816_cycles_total(), all = g_cpu.cycles;
    fprintf(stderr, "interp-stats %s f=%d insns=%llu cycles=%llu of %llu (%.4f%% interpreted)\n",
            when, snes_frame_counter, (unsigned long long)interp816_insns_total(),
            (unsigned long long)ic, (unsigned long long)all, all ? 100.0 * (double)ic / (double)all : 0.0);
}
static void ff3_interp_stats_atexit(void) { ff3_interp_stats("exit"); }

/* Test input (off by default): FF3_INPUT_FILE=<file> replays a frame-exact input movie in snesref's
 * `start:duration:hexmask` format (tools/smv_to_input.py) on controller 1, overriding the host's
 * input for every frame; FF3_INPUT_OFFSET=<k> shifts the movie by k frames (this host boots ~212
 * frames after snes9x). Lets one TAS-derived corpus drive both the oracle and the port. */
typedef struct { int start, dur; uint16_t mask; } Ff3InputEvent;
static Ff3InputEvent *s_inp; static int s_inp_n, s_inp_i, s_inp_off, s_inp_on = -1;
static void ff3_input_load(void)
{
    const char *path = getenv("FF3_INPUT_FILE");
    s_inp_on = 0;
    if (!path) return;
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "ff3-input: cannot open %s\n", path); return; }
    const char *o = getenv("FF3_INPUT_OFFSET"); s_inp_off = o ? atoi(o) : 0;
    char line[128]; int cap = 0;
    while (fgets(line, sizeof line, f)) {
        int a, d; unsigned m;
        if (line[0] == '#' || sscanf(line, "%d:%d:%x", &a, &d, &m) != 3) continue;
        if (s_inp_n == cap) { cap = cap ? cap * 2 : 1024; s_inp = realloc(s_inp, cap * sizeof *s_inp); }
        s_inp[s_inp_n++] = (Ff3InputEvent){ a + s_inp_off, d, (uint16_t)(m & 0x0fffu) };
    }
    fclose(f);
    s_inp_on = 1;
    fprintf(stderr, "ff3-input: %d events from %s (offset %d)\n", s_inp_n, path, s_inp_off);
}
static void ff3_input_apply(void)
{
    if (s_inp_on < 0) ff3_input_load();
    if (!s_inp_on || !g_snes) return;
    const int frame = snes_frame_counter + 1;          /* 1-based frame about to run */
    while (s_inp_i < s_inp_n && s_inp[s_inp_i].start + s_inp[s_inp_i].dur <= frame) s_inp_i++;
    uint16_t m = 0;
    if (s_inp_i < s_inp_n && s_inp[s_inp_i].start <= frame) m = s_inp[s_inp_i].mask;
    g_snes->input1_currentState = m;
}
extern int snes_frame_counter;

/* ── Edition (ADR 0002 + ADR 0032) ──────────────────────────────────────────
 *
 * One title, two cartridges in a single executable. Vanilla is the FF III US
 * v1.1 stock image; Enhanced is the owner's SNES Advance v1.7 patch applied
 * to that same cartridge at build time, with its own generated module and its
 * own save namespace, both shipped in the binary. Which one the session runs is
 * fixed before the guest boots and holds to the end (ADR 0002 §1/§3).
 *
 * The 2026-12-05 pause ("Enhanced cannot boot at all today") was about the
 * framework machinery, not about this port. ADR 0032's boot slice closes it:
 * the fork gains the builtin-variant image callback below, the module registry
 * already knows both trees, and the identity file already names both images.
 *
 * The edition is selected from FF3_EDITION=vanilla|enhanced (default vanilla),
 * which is the whole ADR 0002 §4 stub contract until the Phase 5 start screen
 * replaces only *how* the value is picked. Enhanced is offered when (a) its
 * generated module is linked into this binary and (b) the build has an image
 * for it: either an embedded blob or `FF3_ENHANCED_ROM=<file>` for a
 * development boot, and its digest is in the identity file. It reports absent
 * and boots Vanilla otherwise, so a Vanilla-only build is unchanged, byte for
 * byte.
 */
#include "ff-edition.h"
#include "program_module.h"

/* GameInitialize sets this once, before the machine is reset; every edition
 * decision downstream — which module the machine dispatches into, which image
 * its SnesInit gets, which save namespace is live — reads it. */
static Ff3Edition s_edition = FF3_EDITION_VANILLA;
Ff3Edition ff_current_edition(void) { return s_edition; }

/* ADR 0032: resolve the session's edition and do the one-time framework
 * registrations (builtin image-source callback, variant table) that used to
 * sit inside GameInitialize. Idempotent, so it is safe to call from a host's
 * pre-SnesInit boot hook AND from GameInitialize (which the framework still
 * calls, and calls again on a rebuilt machine): the edition must be known
 * BEFORE the first SnesInit, so the host's boot path can pick the machine's
 * image/module from it. */
void ff_edition_startup(void)
{
    static bool s_started;
    if (s_started) return;
    s_started = true;

    /* Install the builtin image source before any variant can be prepared, so
     * the Enhanced edition supplies its own image and the framework can hand it
     * to SnesInit. The stock (Vanilla) path never consults the callback, and
     * the callback never answers for the stock id, so this changes nothing
     * about Vanilla. */
    ff_enhanced_boot();

    snes_variant_bind_game_info("main", &kGameInfo);
    snes_variant_register_builtin("vanilla", "Final Fantasy III", "main", "ff3", 0,
                                  /*selector screen: none yet*/ 0, 0, 0);

    /* The Enhanced edition is a second builtin variant with its own save
     * namespace, but only when its generated module is actually linked in
     * (which `--module-id enhanced` records) and this build knows what its
     * image should hash to. The framework shows it in the picker when present
     * and reports "not part of this build" when not. */
    const int enhanced_linked = snes_program_module_find("enhanced") != NULL;
    const int enhanced_gated = ff_required_digest(FF3_EDITION_ENHANCED)[0] != '\0';
    const int enhanced_image = getenv("FF3_ENHANCED_ROM") != NULL;
    if (enhanced_linked && (enhanced_gated || enhanced_image))
        snes_variant_register_builtin("enhanced", "Final Fantasy III (Enhanced)",
                                      "enhanced", "ff3", 1,
                                      /* selector screen: none (hack has none) */
                                      0, 0, 0);

    /* Enhanced is only "available" if the module is linked AND the image is
     * reachable (embedded or env-supplied). A wrong digest fails the identity
     * gate later, never the player's session (ADR 0002 §5). */
    const int enhanced_offered = enhanced_linked &&
                                 (enhanced_image || enhanced_gated);
    s_edition = ff_edition_resolve(getenv("FF3_EDITION"), enhanced_offered);
    fprintf(stderr, "ff3-edition: %s\n", ff_edition_name(s_edition));

    /* The customization layer parses its own file beside the executable and
     * arms only the hooks that file names (none by default). It lives here,
     * next to the edition resolution, because it is the same kind of thing: the
     * title's own per-launch configuration, resolved before the machine is
     * reset and held for the session. With no customization.toml the call
     * returns after a failed fopen — which is why this addition cannot change
     * co-sim, replay, or frame hashes. */
    ff3_customization_init();
}

extern const RtlGameInfo kGameInfo;


/* RtlGameInfo.initialize: after the ROM is loaded, before the machine is
 * reset; runs again on a rebuilt machine. The edition and the once-per-process
 * registrations now live in ff_edition_startup() — they must run BEFORE the
 * first SnesInit, which GameInitialize cannot guarantee — so this is just a
 * thin, idempotent call. */
static void GameInitialize(void)
{
    ff_edition_startup();
}

/* Diagnostic (off by default): FF3_ITRACE=<first>:<last> prints every instruction start in that frame
 * range -- interpreted opcodes and region-paced compiled instructions alike, through the bridge's PC
 * hook -- with the CPU master clock, to stderr: "IT <frame> <pc24> <m><x> <master> beam <beamMasterLast> v<line> h<dot>". Two builds whose
 * traces agree have the same per-instruction timing; the first line where they part names the
 * instruction whose charge differs (bug 3b, docs/status). No effect on emulation. */
extern void (*g_interp_bridge_pc_hook)(uint32_t pc24, int m_flag, int x_flag);
static int s_it_from = -1, s_it_to = -1;
static void ff3_itrace(uint32_t pc24, int m, int x)
{
    if (snes_frame_counter >= s_it_from && snes_frame_counter <= s_it_to)
        fprintf(stderr, "IT %d %06X %d%d %llu beam %llu v%u h%u\n", snes_frame_counter, (unsigned)pc24, m, x,
                (unsigned long long)g_cpu.master_cycles,
                (unsigned long long)(g_snes ? g_snes->beamMasterLast : 0),
                g_snes ? (unsigned)g_snes->vPos : 0u, g_snes ? (unsigned)g_snes->hPos : 0u);
}

void GameRunOneFrame(void)
{
    /* FF III polls $4210.7 from the main thread after `play song` (EventCmd_f0/ef/..,
     * $C0:B7A0, $C0:B7CA, $C0:B807): let that poll observe each NMI once even though the NMI
     * handler also reads $4210 (patches/snesrecomp/0002; docs/status). Host configuration,
     * set before the first frame runs; nothing in the runner calls GameSessionReset at boot. */
    static bool configured;
    if (!configured) {
        snes_set_rdnmi_survives_nmi_handler(true);
        /* WaitVblank ($C0:0564): `lda zVBlankFlag / beq` spins on a direct-page flag that only the
         * NMI handler sets, so it is a declared idle poll (snesrecomp docs/IDLE_POLL.md): the bridge
         * replays the wait to the deadline instead of stepping it. FF3_NO_IDLE_POLL=1 disables. */
        /* $7E:7206: the same wait in the cutscene/title program the game decompresses into WRAM
         * (`lda $17 / bne`, $17 cleared by its NMI handler); 36% of interpreted cycles on the New
         * Game replay. A RAM PC is safe to declare: the bridge replays only a stable lap with no
         * write and no volatile read (docs/IDLE_POLL.md guards), whatever code sits there. */
        /* $C5:01B5 / $C5:06AF / $C5:00A3: the sound driver's acknowledgement waits
         * (`cmp $2140 / bne`). Device polls: the bridge replays the lap and re-reads the port live
         * at the interpreted sample point until the SPC700 answers (fork ffvi/dev; research 08). */
        /* $C1:1A26: the battle module's vblank wait (`lda $47 / bne`, cleared only by its interrupt
         * handler); 70% of interpreted cycles in battle-heavy play. */
        if (!getenv("FF3_NO_IDLE_POLL")) {
            interp_bridge_set_idle_poll(0xC00566);
            interp_bridge_set_idle_poll(0x7E7206);
            interp_bridge_set_idle_poll(0xC11A26);
            if (!getenv("FF3_NO_DEVICE_POLL")) {
                interp_bridge_set_idle_poll(0xC501B5);
                interp_bridge_set_idle_poll(0xC506AF);
                interp_bridge_set_idle_poll(0xC500A3);
            }
        }
        if (getenv("FF3_INTERP_STATS")) atexit(ff3_interp_stats_atexit);
        { const char *e = getenv("FF3_ITRACE");
          if (e && sscanf(e, "%d:%d", &s_it_from, &s_it_to) == 2) g_interp_bridge_pc_hook = ff3_itrace; }
        configured = true;
    }
    static int pclog_from = -2;
    if (pclog_from == -2) {
        const char *e = getenv("FF3_PCLOG");
        pclog_from = e ? atoi(e) : -1;
    }
    ff3_input_apply();
    snes_beam_frame_driver_run_frame();
    {
        static int stats_every = -1;
        if (stats_every < 0) { const char *e = getenv("FF3_INTERP_STATS"); stats_every = e ? atoi(e) : 0; }
        if (stats_every > 1 && snes_frame_counter > 0 && snes_frame_counter % stats_every == 0)
            ff3_interp_stats("periodic");
    }
    /* Diagnostic (off by default): FF3_FRAMECLK=<first>[:<last>] prints the CPU master clock and
     * cycle count at the end of each frame in the range, to stderr. Two builds (AOT and LLE) that
     * agree here frame by frame have the same timing; the first frame where they part is where a
     * tier-timing difference starts (docs/status, bug 3). No effect on emulation. */
    {
        static int fclk_from = -2, fclk_to = -1;
        if (fclk_from == -2) {
            const char *e = getenv("FF3_FRAMECLK");
            fclk_from = e ? atoi(e) : -1;
            const char *c = e ? strchr(e, ':') : NULL;
            fclk_to = c ? atoi(c + 1) : 0x7fffffff;
        }
        if (fclk_from >= 0 && snes_frame_counter >= fclk_from && snes_frame_counter <= fclk_to)
            fprintf(stderr, "fclk f=%d master=%llu cycles=%llu\n", snes_frame_counter,
                    (unsigned long long)g_cpu.master_cycles, (unsigned long long)g_cpu.cycles);
    }
    if (pclog_from >= 0 && snes_frame_counter >= pclog_from)
        fprintf(stderr, "pclog f=%d interp_pc=%06X PB=%02X S=%04X\n", snes_frame_counter,
                (unsigned)g_interp816_cur_pc, (unsigned)g_cpu.PB, (unsigned)g_cpu.S);
}

void GameDrawPpuFrame(void)
{
    snes_beam_frame_driver_draw_ppu_frame();
}

void GameSessionReset(void)
{
    /* Rematch / soft-return: clear anything that must not survive a new
     * session. recomp-ai-rules/NETPLAY.md §3 — sticky state that "has always
     * been fine" is the usual desync culprit, because single-player never
     * re-enters the boot path twice in one process. */
    snes_beam_frame_driver_reset();
}

const RtlGameInfo kGameInfo = {
    .title = "finalfantasyiii",
    .initialize = &GameInitialize,
    .run_frame = &GameRunOneFrame,
    .draw_ppu_frame = &GameDrawPpuFrame,
    .save_name_prefix = "save",
    .session_reset = &GameSessionReset,
    .hardware_reset = &GameSessionReset,
    .state_save_extra = &snes_beam_frame_driver_state_save,
    .state_extra_bound = &snes_beam_frame_driver_state_bound,
    .state_load_extra = &snes_beam_frame_driver_state_load,
    .on_state_loaded = &snes_beam_frame_driver_state_loaded,
    .snapshot_guard_identity = &snes_beam_frame_driver_state_identity,
    .snapshot_preflight = &snes_beam_frame_driver_state_preflight,
};
