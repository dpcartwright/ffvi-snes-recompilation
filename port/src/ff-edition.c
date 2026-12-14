/* ADR 0032 — the Enhanced edition's side of the port.
 *
 * The fork change this file needs does not exist in the tree, so this file
 * declares its own seam: a port-supplied image source callback, installed
 * during GameInitialize, that returns the image the named edition must boot.
 * The framework consults it once per variant prepare, so the fork's own patch
 * is one call site wide — and Vanilla never reaches it.
 *
 * This file keeps one job: the image under the edition's name. It does not
 * register or select variants, does not rebuild machines, and never switches
 * a live session.
 */
#include "ff-edition.h"
#include "game_rtl.h"          /* snes_variant_find, kGameInfo */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "content_variant.h"
#include "snesrecomp_rom_identity.h"  /* generated from port/rom_identity.txt */
#include "util.h"

/* The build supplies an embedded image here; a build without one (or a
 * developer pointing FF3_ENHANCED_ROM at their own copy of the patched
 * cartridge) answers NULL and the edition reports absent. */
extern const unsigned char ff_ed_image[] __attribute__((weak));
extern const unsigned int ff_ed_image_len __attribute__((weak));

static const uint8_t *resolve_embedded_image(size_t *size)
{
    const char *path = getenv("FF3_ENHANCED_ROM");
    if (path && path[0]) {
        size_t n = 0;
        unsigned char *buf = ReadWholeFile(path, &n);
        if (!buf) {
            fprintf(stderr, "ff-edition: FF3_ENHANCED_ROM unreadable: %s\n", path);
            return NULL;
        }
        *size = n;
        return buf;
    }
    /* A weak symbol nothing defined reads as a null address, and a defined but
     * empty image carries no more information: both answer "no image". Testing
     * the array by name rather than taking its address is meaningful for the
     * defined case too — it is the declared object, not a
     * possibly-typed alias of it. No build in this tree supplies ff_ed_image
     * today, so this branch is for the day one does. */
    if (!ff_ed_image || ff_ed_image_len == 0) return NULL;
    *size = (size_t)ff_ed_image_len;
    return ff_ed_image;
}

/* The fork's image-source callback (see docs/CONTENT_VARIANTS.md and ADR 0032
 * decision 2): the image the named edition must boot, or NULL to use the
 * launched cartridge. The framework calls it before selecting the module and
 * again before SnesInit, so the answer must be process-lifetime — which it is,
 * since it is either an embedded blob or the file the caller named. */
static const uint8_t *enh_image_source(const char *id, size_t *size, int *owned)
{
    if (!id || strcmp(id, "enhanced") != 0) return NULL;   /* Vanilla: launched */
    const uint8_t *img = resolve_embedded_image(size);
    if (!img) {
        fprintf(stderr, "ff-edition: no image for '%s' (blob absent, FF3_ENHANCED_ROM unset)\n",
                id);
        return NULL;
    }
    *owned = 0;
    return img;
}

void ff_enhanced_boot(void)
{
    /* The callback is installed once (GameInitialize is once per process);
     * every later machine rebuild consults it through the same variant prepare.
     */
    snes_variant_set_image_source(enh_image_source);
}

Ff3Edition ff_edition_resolve(const char *wanted, int registered)
{
    if (!wanted || !wanted[0] || strcmp(wanted, "vanilla") == 0)
        return FF3_EDITION_VANILLA;
    if (strcmp(wanted, "enhanced") == 0) {
        if (registered && ff_required_digest(FF3_EDITION_ENHANCED)[0])
            return FF3_EDITION_ENHANCED;
        fprintf(stderr, "ff3-edition: Enhanced unavailable in this build; Vanilla\n");
        return FF3_EDITION_VANILLA;
    }
    fprintf(stderr, "ff3-edition: unknown FF3_EDITION '%s'; Vanilla\n", wanted);
    return FF3_EDITION_VANILLA;
}

const char *ff_edition_name(Ff3Edition e)
{
    return e == FF3_EDITION_ENHANCED ? "enhanced" : "vanilla";
}

/* The digest the edition's image must hash to, from the identity file. The
 * build gate lives in rom_identity.txt; at runtime this value is the required
 * image digest ff_boot.c passes to snes_variant_prepare_id(), where the
 * framework hashes the image the edition will actually boot and refuses it on
 * a mismatch. For a builtin variant the module's own descriptor is not the
 * gate on this path — nothing verifies the generated module's digest before it
 * is selected — and the stock keys for Vanilla are checked by the framework's
 * own boot path, not by this module. An empty string is a normal "this build
 * carries no second edition" answer and means there is nothing to check. */
const char *ff_required_digest(Ff3Edition e)
{
    return e == FF3_EDITION_ENHANCED ? SNESRECOMP_ENHANCED_ROM_SHA256
                                     : SNESRECOMP_ROM_EXPECTED_SHA256;
}
