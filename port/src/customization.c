/*
 * Final Fantasy III — customization layer.
 *
 * Parses customization.toml (format: `[ff3.section]` header, then
 * `key = value` lines, `#` comments) and applies the customizations it
 * names. The file lives beside the executable, beside config.ini; the
 * framework never reads it, so this file is the port's own config surface.
 *
 * THE INVARIANT (do not break it): with no customization.toml beside the
 * executable, the ONLY thing this file ever does is one failed fopen in
 * load_customization_file() — no registration, no state, no runtime
 * effect. With the file present, what it can arm are exactly two seams,
 * both outside the deterministic path:
 *
 *   [ff3.input]  remap = "old:new[,old:new...]"
 *       A pure 1:1 button remap (e.g. "a:b" = pressing A produces B),
 *       installed with snes_mod_register_input_transform (mod_runtime.h
 *       330). The desktop host applies registered transforms to each
 *       LOCAL seat's 12-bit button word before the word reaches the
 *       netplay exchange, replay recording, run-ahead and the guest
 *       (mod_runtime.h:312-315), so the transform is part of the input
 *       stream every consumer sees — replay-safe by construction, and
 *       the framework itself calls it deterministic.
 *
 *   [ff3.frame]  slow_motion = 0|1|2|3
 *       Host pacing only: 0 = stock, 1 = 4×, 2 = 2×, 3 = 1.5× the stock
 *       wall-clock budget per guest frame. It never touches guest state;
 *       the guest still executes one frame per frame event, and the host
 *       (never the guest, never the co-sim, never the headless hash
 *       driver) spends the extra wall-clock in between.
 *
 * Anything else the file names is ignored with a stderr note, and any
 * malformed line is reported with its line number while the rest of the
 * file still loads.
 *
 * The file format is the bare minimum: one `[ff3.section]` header per
 * customization, then `key = value` lines, `#` comments at any leading
 * position, and optional double quotes around a string value. The parser
 * here is pure C11 and touches nothing outside the C standard library.
 */

#include "customization.h"

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The 12-bit button word lives in one place in the framework
 * (snes_overlay_draw.h); include it so this file names bits, not magic
 * numbers. It carries nothing but the SNES_PAD_* defines and a couple of
 * UI constants. */
#include "snes_overlay_draw.h"

/* Registration functions and the input-transform contract — the same
 * headers the framework's own glue includes (common_rtl.c:45,
 * host_main.c:96). */
#include "mod_runtime.h"

/* ── parsed state ────────────────────────────────────────────────────────────
 * All zero = stock. Read by the hooks below; never written by the guest. */

/* One remap rule: the player's physical button `from` acts in-game as
 * button `to` (12-bit SNES_PAD_* bit positions). At most FF3_MAX_REMAP
 * rules; parse_remap() enforces it, and the count is zero without a
 * config file — so the transform below is a no-op then too. */
#define FF3_MAX_REMAP 12
typedef struct { unsigned from, to; } RemapRule;
static RemapRule s_rules[FF3_MAX_REMAP];
static int s_rule_count = 0;

/* [ff3.frame] slow_motion: 0 = stock; 1..3 = named multiples of the
 * stock per-frame wall-clock budget. Read by the host's pacing clock
 * (see ff3_custom_slow_motion_extra_ms), never by the guest. */
static int s_slow_motion = 0;

/* Frame counter for the frame callback (log-only; see custom_frame_callback). */
static unsigned long s_frame_ticks = 0;

/* ── input transform ──────────────────────────────────────────────────────── */

/* Registered with snes_mod_register_input_transform (mod_runtime.h:330)
 * when a remap is configured. Contract (mod_runtime.h:306-331): called
 * once per local seat per real frame with that seat's 12-bit word; the
 * framework masks the result to 0x0FFF; the transform may keep its own
 * state but must not write guest memory.
 *
 * For each rule, the `from` bit moves to the `to` bit: a pressed `from`
 * is consumed, `to` is set whether or not the player pressed it. An
 * un-pressed button passes through unchanged. With no rules (the stock
 * build) this loop is empty and the word returns as it came.
 *
 * Each rule is matched against the ORIGINAL word, not the output built so
 * far: rules are independent rewrites of the player's own presses, never
 * chains through each other. Testing `out` instead let rule i+1 see bits
 * rule i had just placed (`a:b,b:c` then sent C for a bare A press, and
 * any later rule could fire off a bit only an earlier rule had set),
 * contradicting the pass-through promise above. Two rules sharing a
 * button are already rejected by parse_remap(), so a button can only ever
 * be claimed by at most one rule and the remaining collision is harmless:
 * the player pressing A *and* B under `a:b,b:c` lands on both bits. */
static uint16_t custom_input_transform(uint16_t buttons, const SnesModInputContext *ctx)
{
    (void)ctx; /* seat / WRAM / axes: not needed for a pure remap. */
    uint16_t out = buttons;
    for (int i = 0; i < s_rule_count; i++) {
        unsigned f = s_rules[i].from, t = s_rules[i].to;
        if (buttons & f) out = (uint16_t)((out & ~f) | t);
    }
    return (uint16_t)(out & 0x0fffu);
}

/* ── frame callback ────────────────────────────────────────────────────────── */

/* Registered with snes_mod_register_frame_callback (mod_runtime.h:302)
 * when slow-motion is on. The framework invokes it once per real,
 * non-speculative frame (common_rtl.c:1091-1092), and NOT on a
 * speculative frame (the framework's guard).
 *
 * It has to do nothing but acknowledge the setting. The actual slowdown
 * belongs to the host's pacing clock, which the port reads through
 * ff3_custom_slow_motion_extra_ms; what this hook guarantees is that the
 * customization's state is live — which is all the framework needs for a
 * presentation-only classification.
 *
 * The headless driver does not link the desktop host's input/pacing
 * path (port/CMakeLists.txt ff3_headless), so this callback is never
 * even registered there; the hash paths cannot see it. */
static void custom_frame_callback(void)
{
    s_frame_ticks++;
    if (s_frame_ticks == 1)
        fprintf(stderr, "ff3-custom: slow_motion=%d active (host pacing only; guest frame rate unchanged)\n",
                s_slow_motion);
}

/* ── small parsers ─────────────────────────────────────────────────────────── */

/* Button name -> SNES_PAD_* bit, or -1. Same names host_main.c's pad
 * gesture parser accepts. */
static int parse_button(const char *name)
{
    static const struct { const char *name; unsigned bit; } kNames[] = {
        {"b",      SNES_PAD_B},      {"y",      SNES_PAD_Y},
        {"select", SNES_PAD_SELECT}, {"start",  SNES_PAD_START},
        {"up",     SNES_PAD_UP},     {"down",   SNES_PAD_DOWN},
        {"left",   SNES_PAD_LEFT},   {"right",  SNES_PAD_RIGHT},
        {"a",      SNES_PAD_A},      {"x",      SNES_PAD_X},
        {"l",      SNES_PAD_L},      {"r",      SNES_PAD_R},
    };
    for (unsigned i = 0; i < sizeof(kNames) / sizeof(kNames[0]); i++)
        if (!strcmp(name, kNames[i].name)) return (int)kNames[i].bit;
    return -1;
}

/* Parse `remap = "old:new[,old:new...]"` into the rule table. A button
 * may not appear on either side of two rules (that would be ambiguous).
 * On syntax error prints the problem and returns 0 (no remap armed). */
static int parse_remap(const char *value, int *count)
{
    RemapRule rules[FF3_MAX_REMAP];
    int n = 0;
    const char *p = value;
    while (*p) {
        while (*p == ' ' || *p == ',' || *p == '\t') p++;
        if (!*p) break;
        const char *sep = strchr(p, ':');
        if (!sep) { fprintf(stderr, "ff3-custom: remap: missing ':' in '%s'\n", p); return 0; }
        char src[16], dst[16];
        size_t n_src = (size_t)(sep - p);
        if (n_src == 0 || n_src >= sizeof(src)) { fprintf(stderr, "ff3-custom: remap: bad entry '%s'\n", p); return 0; }
        memcpy(src, p, n_src); src[n_src] = 0;
        const char *d = sep + 1;
        size_t m = 0;
        while (m + 1 < sizeof(dst) && d[m] && d[m] != ',') { dst[m] = d[m]; m++; }
        dst[m] = 0;
        int sb = parse_button(src), db = parse_button(dst);
        if (sb < 0 || db < 0) { fprintf(stderr, "ff3-custom: remap: unknown button in '%s:%s'\n", src, dst); return 0; }
        if (n >= FF3_MAX_REMAP) { fprintf(stderr, "ff3-custom: remap: too many rules\n"); return 0; }
        for (int i = 0; i < n; i++)
            if (rules[i].from == (unsigned)sb || rules[i].to == (unsigned)sb ||
                rules[i].from == (unsigned)db  || rules[i].to == (unsigned)db) {
                fprintf(stderr, "ff3-custom: remap: '%s' listed twice\n", src); return 0;
            }
        rules[n].from = (unsigned)sb;
        rules[n].to = (unsigned)db;
        n++;
        p = sep + 1 + m;
    }
    if (!n) { fprintf(stderr, "ff3-custom: remap: empty\n"); return 0; }
    for (int i = 0; i < n; i++) s_rules[i] = rules[i];
    *count = n;
    return 1;
}

/* Parse the slow_motion value; bad values are reported and treated as 0. */
static int parse_slow_motion(const char *value)
{
    if (!strcmp(value, "0") || !strcmp(value, "false")) return 0;
    if (!strcmp(value, "1") || !strcmp(value, "true")) return 1;
    if (!strcmp(value, "2")) return 2;
    if (!strcmp(value, "3")) return 3;
    fprintf(stderr, "ff3-custom: slow_motion: unknown value '%s' (0..3)\n", value);
    return 0;
}

/* A key under a known section. */
static void apply_setting(const char *section, const char *key, const char *value)
{
    if (!strcmp(section, "ff3.input")) {
        if (!strcmp(key, "remap")) {
            int n = 0;
            if (parse_remap(value, &n)) {
                s_rule_count = n;
                fprintf(stderr, "ff3-custom: input remap armed (%d rule%s)\n",
                        n, n == 1 ? "" : "s");
            }
        } else {
            fprintf(stderr, "ff3-custom: ignoring [ff3.input] unknown key '%s'\n", key);
        }
    } else if (!strcmp(section, "ff3.frame")) {
        if (!strcmp(key, "slow_motion")) {
            s_slow_motion = parse_slow_motion(value);
            if (s_slow_motion) fprintf(stderr, "ff3-custom: frame slow_motion = %d\n", s_slow_motion);
        } else {
            fprintf(stderr, "ff3-custom: ignoring [ff3.frame] unknown key '%s'\n", key);
        }
    } else {
        /* Reserved sections (widescreen, accessibility, audio) would need
         * a new host hook (prepare_frame/draw_frame/mixer) and are not
         * part of this build; say so rather than fail silently. */
        fprintf(stderr, "ff3-custom: ignoring unknown section [%s]\n", section);
    }
}

/* Trim leading whitespace; return NULL when the line is empty or a
 * comment. */
static const char *trim(const char *line)
{
    while (*line == ' ' || *line == '\t' || *line == '\r' || *line == '\n') line++;
    if (!*line || *line == '#') return NULL;
    return line;
}

/* Split a `key = value` line into trimmed, unquoted parts. Writes into
 * `key`/`val` (each `cap` bytes). Returns 0 on a malformed or oversized
 * line. */
static int split_kv(char *line, char *key, char *val, size_t cap)
{
    char *eq = strchr(line, '=');
    if (!eq) return 0;
    *eq = 0;
    char *k = (char *)trim(line);
    char *v = (char *)trim(eq + 1);
    if (!k || !v) return 0;
    size_t klen = strlen(k);
    while (klen > 0 && (k[klen - 1] == ' ' || k[klen - 1] == '\t')) k[--klen] = 0;
    size_t len = strlen(v);
    if (len >= 2 && v[0] == '"' && v[len - 1] == '"') { v[len - 1] = 0; v++; }
    if (strlen(k) >= cap || strlen(v) >= cap) return 0;
    strcpy(key, k);
    strcpy(val, v);
    return 1;
}

/* Read one line; 0 at EOF. Trailing CR/LF is trimmed by the caller. */
static int read_line(FILE *f, char *out, size_t cap)
{
    size_t n = 0;
    int c;
    while ((c = fgetc(f)) != EOF) {
        if (c == '\n') break;
        if (n + 1 < cap) out[n++] = (char)c;
    }
    out[n] = 0;
    if (c == EOF && n == 0) return 0;
    return 1;
}

/* Parse one candidate path; 1 if the file existed and was read. */
static int parse_customization_file(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    char section[64] = "";
    char line[512];
    int lineno = 0;
    while (read_line(f, line, sizeof(line))) {
        lineno++;
        const char *s = trim(line);
        if (!s) continue;
        if (*s == '[') {
            const char *close = strchr(s, ']');
            if (!close) { fprintf(stderr, "ff3-custom: %s:%d: bad section header\n", path, lineno); continue; }
            size_t n = (size_t)(close - s - 1);
            if (n == 0 || n >= sizeof(section)) {
                fprintf(stderr, "ff3-custom: %s:%d: bad section name\n", path, lineno);
                continue;
            }
            memcpy(section, s + 1, n);
            section[n] = 0;
            continue;
        }
        if (!*section) { fprintf(stderr, "ff3-custom: %s:%d: key outside a section\n", path, lineno); continue; }
        char key[64], val[256];
        if (!split_kv(line, key, val, sizeof(key))) { fprintf(stderr, "ff3-custom: %s:%d: malformed line\n", path, lineno); continue; }
        apply_setting(section, key, val);
    }
    fclose(f);
    return 1;
}

/* The host's own config search (host_main.c:4201-4205) is "beside the
 * executable" and "the current directory" — the launcher runs the game
 * from its own directory, and a plain terminal launch usually has the
 * cwd be the exe dir anyway. We look for customization.toml relative to
 * the working directory; a missing file is the default and NOT an error.
 * (The framework resolves its own settings against the executable path;
 * without argv[0] we cannot, so a config beside the executable is found
 * only when the working directory is that directory, which is the shape
 * both the launcher and a terminal launch leave the cwd in.) */
static const char *const kCustomizationCandidates[] = {
    "customization.toml",
};

static int load_customization_file(void)
{
    for (unsigned i = 0; i < sizeof(kCustomizationCandidates) / sizeof(kCustomizationCandidates[0]); i++)
        if (parse_customization_file(kCustomizationCandidates[i])) return 1;
    return 0;
}

/* Init guard so the parse pass runs exactly once per process (the
 * function is called from GameInitialize, which can run more than once
 * when the machine is rebuilt — see game_rtl.c). */
static bool s_init_done;

/* ── init ─────────────────────────────────────────────────────────────────── */

void ff3_customization_init(void)
{
    if (s_init_done) return;
    s_init_done = true;
    if (!load_customization_file()) return;  /* stock build: nothing armed */

    if (s_rule_count)
        snes_mod_register_input_transform(custom_input_transform);
    if (s_slow_motion)
        snes_mod_register_frame_callback(custom_frame_callback);
}

/* Test-only: see customization.h. */
void ff3_customization_reset_for_tests(void)
{
    s_init_done = false;
    s_rule_count = 0;
    s_slow_motion = 0;
    s_frame_ticks = 0;
}

/* ── host pacing query ───────────────────────────────────────────────────── */

/* The extra milliseconds of wall-clock per guest frame the host should
 * spend; 0 = stock. The desktop host's pacing clock (host_clock.c) reads
 * it — the port exposes the query, and the value is the only thing
 * host-side about the rule. It is NEVER read by the guest or by the
 * headless hash driver, so the co-sim / replay / hash paths are
 * identical whether or not it is nonzero. */
int ff3_custom_slow_motion_extra_ms(void)
{
    switch (s_slow_motion) {
        case 1: return 60000 / 60 * 3; /* 4x budget = 3 extra frame-time */
        case 2: return 60000 / 60;     /* 2x */
        case 3: return 60000 / 60 / 2;  /* 1.5x */
        default: return 0;              /* stock */
    }
}
