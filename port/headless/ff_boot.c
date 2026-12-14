/* ADR 0032 boot slice, shared body. See ff_boot.h for the contract.
 *
 * This file holds no fork-state knowledge of its own. Everything about which
 * edition a session runs, what digest it must match, and what image it boots
 * lives in game_rtl.c (the edition resolution) and ff-edition.c (the image
 * source callback + identity); this file's job is to keep the *machine* and
 * the *selected edition* from disagreeing at the one moment that matters,
 * which is the boot of the machine.
 *
 * The desktop host (host_main.c) and the headless hash driver (ff3_headless.c)
 * call `ff_prepare` with the same shape of argument: the launched image, its
 * size, and a place to report what SnesInit must be handed next.
 */
#include "ff_boot.h"
#include "ff-edition.h"

#include <stdio.h>
#include <string.h>

#include "content_variant.h"

int ff_prepare(const uint8_t *rom, size_t size,
               const uint8_t **image_out, size_t *image_size_out, int *owned_out,
               char *err, size_t err_cap)
{
    /* Resolve the session's edition before the branch below reads it — this
     * call is the one entry point, so every host resolves it here. Resolution
     * is idempotent through ff_edition_startup(). */
    ff_edition_startup();

    if (err && err_cap) err[0] = '\0';
    if (!image_out || !image_size_out || !owned_out) {
        if (err) snprintf(err, err_cap, "missing output arguments");
        return 0;
    }

    /* Vanilla: no machine rebuild, no variant call, no copy — that is exactly
     * what the framework already does, and it is why Vanilla's gates are
     * unchanged. */
    if (ff_current_edition() == FF3_EDITION_VANILLA) {
        *image_out = rom;
        *image_size_out = size;
        *owned_out = 0;
        return 1;
    }

    /* Enhanced: ask the framework to prepare it. It verifies (and selects) the
     * module, installs the save namespace, and hands back the image to boot —
     * from ff-edition.c's image source, not from the launched cartridge.
     *
     * `snes_variant_prepare_id`, not `snes_variant_prepare`: the stock entry
     * point passes a NULL required digest, so `want_set` inside the framework
     * is false and its image check (content_variant.c) never runs — the port
     * digest would only ever be consulted for emptiness by
     * ff_edition_resolve(). Hand it the edition's digest instead: for a
     * builtin variant the digest applies to the image the port's callback
     * returned, which is what actually boots. An empty digest (a build with no
     * declared Enhanced image) still passes NULL, so such a build behaves
     * exactly as before — and Vanilla never takes this branch at all. */
    const SnesContentVariant *v = snes_variant_find("enhanced");
    if (!v) {
        snprintf(err, err_cap, "no 'enhanced' variant registered in this build");
        return 0;
    }
    const char *required = ff_required_digest(FF3_EDITION_ENHANCED);
    const int digest_declared = required[0] != '\0';
    int rc = snes_variant_prepare_id(v, /*profile*/ 1, rom, size,
                                     digest_declared ? required : NULL,
                                     image_out, image_size_out, owned_out,
                                     err, err_cap);
    fprintf(stderr, "ff-boot: required image digest %s\n",
            digest_declared ? "declared, image hashed against it"
                            : "absent, image not checked");
    if (rc) {
        fprintf(stderr, "ff-boot: machine will boot '%s' with %zu-byte image\n",
                v->decl.id, *image_size_out);
    } else {
        fprintf(stderr, "ff-boot: enhanced machine NOT prepared: %s\n", err);
    }
    return rc;
}
