/*
 * Final Fantasy III — customization layer.
 *
 * The port's own config-driven tuning surface. One file beside the
 * executable, customization.toml, with the format in customization.c:
 * `[ff3.section]` headers, `key = value` pairs, `#` comments. The framework
 * never parses it; it is owned by the port, exactly like config.ini is the
 * host's. A missing file means every value below is its stock default and
 * every hook below is a no-op -- the binary behaves byte-identically to a
 * build with no layer at all (the only observable difference is one
 * stderr line when the file exists).
 *
 * The two shipped customizations, and WHY they are safe:
 *
 *  - [ff3.input] remap: a button word transform installed with
 *    snes_mod_register_input_transform (mod_runtime.h:330). The desktop
 *    host applies registered transforms to each local seat's 12-bit word
 *    before the word reaches the netplay exchange, replay recording,
 *    run-ahead and the guest (mod_runtime.h:312-315), so the transform is
 *    part of the input stream on every consumer — replay-safe by
 *    construction.
 *  - [ff3.frame] slow_motion: a host-pacing rule evaluated inside the
 *    framework's per-frame callback (snes_mod_register_frame_callback,
 *    mod_runtime.h:302), which fires on non-speculative frames only
 *    (common_rtl.c:1091-1092). It never touches guest state: the guest
 *    still executes one frame per callback and per pause; only the rate at
 *    which the host supplies real frames changes. The headless hash driver
 *    supplies its own input stream and paces by guest frame, so it stays
 *    on the stock path (the rule is armed, but the frame callback that
 *    would enforce it is host-side and the headless build never loads one;
 *    see ff3_custom_slow_motion_extra_ms in customization.c).
 *
 * With NO customization.toml: no registration happens at all —
 * ff3_customization_init() returns before arming anything — and so the
 * co-sim / replay / frame-hash paths are literally unchanged.
 */
#ifndef FF3_CUSTOMIZATION_H
#define FF3_CUSTOMIZATION_H

#include <stdint.h>

/* Parse customization.toml (beside the executable's config.ini — same
 * search order the host applies to config.ini) and arm the customization
 * hooks the file asks for. Called once from GameInitialize (port/src/
 * game_rtl.c), after the edition/mod state has resolved and before the
 * first frame; idempotent. Absence of the file is the default and is not
 * an error. A malformed line is reported to stderr with its line number and the
 * rest of the file still loads (last valid value wins). */
void ff3_customization_init(void);

/* Test-only: undo the init guard and all parsed state so a caller can run
 * a fresh parse pass against a different file. The production build never
 * calls this. */
void ff3_customization_reset_for_tests(void);

/* The button-word remap rule: 0 = stock (no transform). When nonzero, the
 * host's local seat word passes through custom_input_transform, which
 * swaps the two buttons named by `[ff3.input] remap = "a:b"` (see
 * customization.c). */
int ff3_custom_remap_active(void);

/* Slow-motion frame-pacing rule: the wall-clock budget (in milliseconds)
 * the host should spend per guest frame, or 0 when the customization is
 * off (= stock pacing). [ff3.frame] slow_motion = 1|2|3 => 4x|2x|1.33x of
 * the stock budget. Host paces from; the headless driver ignores it.
 * (No caller in this build yet wires it into the pacing clock — the
 * framework exposes no pacing hook to the port today. It is the value
 * host_main.c's host_clock would consume; see customization.c.) */
int ff3_custom_slow_motion_extra_ms(void);

#endif /* FF3_CUSTOMIZATION_H */
