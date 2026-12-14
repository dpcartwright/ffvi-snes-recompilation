/* ADR 0032 — the port's edition seam.
 *
 * game_rtl.c declares the enum here so both the edition half of the port and
 * the boot helper (port/headless/ff_boot.c) agree on it without a cycle.
 */
#ifndef FF_EDITION_H
#define FF_EDITION_H

#include <stddef.h>   /* size_t */

typedef enum { FF3_EDITION_VANILLA, FF3_EDITION_ENHANCED } Ff3Edition;

/* Defined in ff-edition.c. */
void ff_enhanced_boot(void);
/* Resolve the session edition + register variants (idempotent); game_rtl.c.
 * Hosts call this from a pre-SnesInit boot hook so the edition is known at
 * boot; GameInitialize still calls it (idempotent) for framework rebuilds. */
void ff_edition_startup(void);
Ff3Edition ff_edition_resolve(const char *wanted, int registered);
const char *ff_edition_name(Ff3Edition e);
const char *ff_required_digest(Ff3Edition e);
Ff3Edition ff_current_edition(void);

#endif /* FF_EDITION_H */
