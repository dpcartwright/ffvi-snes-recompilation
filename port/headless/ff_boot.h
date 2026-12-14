/* ADR 0032 boot slice — the shared edition seam.
 *
 * Both hosts (the desktop host via host_main.c and the headless hash driver)
 * build the machine from a launched cartridge. For Vanilla that is the whole
 * story: the machine the framework builds is the machine Vanilla runs on, and
 * this file changes nothing about it. For Enhanced the same machine is built,
 * but with the edition's own generated module selected and its own embedded
 * image handed to SnesInit — which is ADR 0032's boot slice.
 *
 * Only one function is shared between the two hosts: `ff_prepare`, which
 * turns "which edition does this session run?" into "which image does the next
 * SnesInit get, and which module is live when it runs". The fork does the
 * latter half (`snes_variant_prepare`), the port does the former (see
 * port/src/game_rtl.c and port/src/ff-edition.c).
 */
#ifndef FF_BOOT_H
#define FF_BOOT_H

#include <stddef.h>
#include <stdint.h>

/* Hand the next SnesInit its image. For Vanilla these are exactly the
 * launched bytes; for Enhanced they are the embedded blob (or the file named
 * by FF3_ENHANCED_ROM) which ff-edition.c's image source returns. On failure
 * `err` explains why and `*image_out` is untouched. `*owned_out` is 1 only
 * when the caller owns the image and must free it; the enhanced blob is
 * process-lifetime storage, so it is 0 for both editions. */
int ff_prepare(const uint8_t *rom, size_t size,
               const uint8_t **image_out, size_t *image_size_out, int *owned_out,
               char *err, size_t err_cap);

#endif /* FF_BOOT_H */
