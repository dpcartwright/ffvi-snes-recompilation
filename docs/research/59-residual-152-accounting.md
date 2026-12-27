# Residual 152-cycle accounting (885k playthrough, fork 563e870b)

Measured 2026-12-12 by an agent on two arm64 measurement machines. Reproduced 43 insns / 152 cycles / of=40,302,065,620,
per-segment 26/6/0/48/21/0/15/36, instrument self-validating (dropped_cost_samples=0) via
SNESRECOMP_TIER2_CAPTURE=1 keyed on (pc24,m,x,e), summed over the 8 segments.

CAVEAT: the per-PC costs and the sum are measurement-backed; the mechanism/naming column is the
report's ATTRIBUTION and was NOT independently re-verified (its cited marker string
'MMIO remains authoritative LLE' does not exist in the tree; region_pacing.mmio_guard does).
Treat 'DEFECT' as 'not one of the three named by-design classes', not as an established defect.

mechanism                  PCs                                       cyc ins  by-design/defect
----------------------------------------------------------------------------------------------------------------
E=1 reset prologue         $00FF00 $00FF01 $00FF02                     6   3  by design (the 3 guards)
cold-boot 1b handback      $C0001B                                     2   1  by design (1 insn, XCE)
field NMI entry            $C0C651 $C0C654 $C0C656 $C0C658 $C0C65A $C0C65C   60  24  DEFECT (entry-side)
menu guard                 $C30372 $C30374                            18   4  DEFECT (guard rejoin)
menu guard 2               $C33181 $C33184                            12   2  DEFECT (guard rejoin)
world menu guard           $C38EFB $C38EFE $C38F01 $C38F04            24   4  DEFECT (guard rejoin)
PLP width guard (P3)       $C200CB                                    30   5  by design (recorded)
----------------------------------------------------------------------------------------------------------------
TOTAL                      19 distinct (PC,mx,e) rows                152  43
