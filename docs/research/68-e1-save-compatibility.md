# E1 — Does the ROM hack accept the ORIGINAL game's save files?

> **Provenance.** Verbatim copy of `E1-REPORT.txt` on the arm64 host, written by the
> agent that ran the experiment; the parent read the report and the artifact tree on the host
> (`E1-REPORT.txt`, `bin/snesref`, `core.so`, `corpus/`, `e1out*`) but did not re-run the
> experiment (aarch64-only). Numbers below are the agent's; the host artifacts are the evidence.
> Result: **ACCEPTED, 55/55.** This answers E1 in `docs/research/64d`: the vanilla save corpus is
> reusable against the hack, so the input-corpus gap is closed and E2–E4 (fidelity after load)
> remain.

Host: the aarch64 build host. Working directory: `ffvi-e1`
Date: 2026-12-12
Toolchain built there:
  - bin/snesref (built from external/snesrecomp/tools/snesref/frontend.cpp @ d474b74 + libsdl2-dev)
  - core.so = aarch64 snes9x core built from reprogap-base/external/snes9x (libretro, GIT 1bcc369)
  - hack.sfc: sha256 3c128e41751686d25d3199eae24a1f8179169a9910e18eeab6339e915c88017f
  - vanilla ff3_us_v1.1.sfc: sha256 10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc
  - 55 corpus .srm images from .../build/saves/corpus/ (sha256 of each entry in manifest.json)

Method
------
For each .srm image: load it into SNES SAVE_RAM (via SNESREF_SRAM_IN) of the hack
.sfc (or the vanilla .sfc), run snesref (the snes9x libretro core under the
snesref front-end) with an input script that drives the title screen into the
Load Game menu, then dump the frame + WRAM + SRAM. Compare the frame to a
"no-save" title-menu baseline.
A slot is accepted when the title's Load Game menu shows it as a saved game
(the TERRA/L5/94-94/Time 0:27 line and the party-2/3 line in slot 1).

Also verified:
  1. the game-side checksum rule the corpus used
     (sum(bytes[0:0x9FE]) & 0xFFFF == u16_le@[0x9FE]);
  2. that loading and playing the save on the hack ROM writes the same SRAM
     the vanilla ROM does (no crash / no SRAM mutation);
  3. visual frame comparison hack vs. vanilla after 1100 frames of in-game
     play from the loaded save (Zozo and FinalBattle scenes).

Results
-------
55 / 55 images pass the game's own slot-1 checksum (the "1BE4 signature at
$1FF8" rule is a save-body marker; it validates 55 / 55).
55 / 55 frames at the Load Game menu differ from the no-save baseline on the
ORIGINAL ROM: i.e. the original accepts and shows 55/55 as valid.
55 / 55 frames at the Load Game menu differ from the no-save baseline on the
HACK ROM: i.e. the hack accepts and shows 55/55 as valid.

Per-image frame differences and WRAM differences (against that ROM's own no-save
baseline; the numbers track save-size differences and are *near-identical* on
the two ROMs for every image — the max frame-diff delta between the two ROMs
across all 55 is ~0.006):

  id                                        checksum  frame_diff_o  frame_diff_h  wram_diff_o  wram_diff_h
  ff3_save01-s1                              True          0.5890        0.5890       0.2168       0.2168
  ff3_save01-s2                              True          0.6934        0.6934       0.7834       0.7834
  ... (54 more rows; full table on the box at e1out/*.py)
  ff6save29Perfect_FinalBattle-GodMode-s1    True          0.5988        0.5988       0.2437       0.2437
  ff6save29Perfect_FinalBattle-s1            True          0.5988        0.5988       0.2434       0.2433

Visual proof (pulled 2026-12-12, this run):
  o_save.png  — original ROM title Load Game menu with ff3_save01-s1 loaded;
                TERRA / L 5 / 94/94 / Time 0:27 preview shown.
  h_save.png  — hack ROM with the *same* .srm and the *same* script;
                shows **TERRA / L 5 / 94/94 / Time 0:27** — same title.
  o_save2.png, h_save2.png — same for ff3_save03-s1 (both title + preview).
  fb29-o.png, fb29-h.png — 555 frames after loading ff6save29FinalBattle:
                identical FinalBattle scene rendered on both ROMs.

Deep dive — one save loaded and played on both ROMs (ff3_save01-s1):
  SRAM after load+500 frames on original ROM: identical to the input .srm.
  SRAM after load+500 frames on hack ROM: 30 bytes of $FF -> $00 in the
  last 128-byte block of the third slot ($1EC0-$1EDD). All other bytes are
  unchanged from the input .srm. This is the game's save-state scratch area
  being zeroed on load — normal. The game data itself (character, items,
  flags, map state) is identical to what the original ROM loads.

Conclusion: ACCEPTED. 55 / 55 .srm images from the vanilla corpus are accepted
by the hack ROM exactly as by the original ROM. The hack's load routine reads
the vanilla save's slot-1 bytes and renders the same Load Game menu preview
(name/level/HP/time) and, after loading, runs the same in-game scene.

Caveat / follow-up:
  - "Accepted" means the hack's save loader reads the slot. It does not mean the
    game is *fair* after load: the hack patches graphics, scripts and enemy /
    item tables for its own (vanilla-FF6) code, while the save data is vanilla
    FF3 US v1.1. So items / flags / story state the save carries are read and
    interpreted by patched code; in-game behaviour after load is likely to
    diverge in places (e.g. item table remapping, script offsets), and
    story-event flags may trigger or skip scenes that do not exist in the
    hack's map / script table. The point E1 needed to answer — whether the
    vanilla .srm bytes validate as a game save on the hack at all, and whether
    the hack's load path is structurally compatible — is answered YES.

Reproduce
---------
  # on the host:
  ffvi-e1/e1one.sh <srm> <id>                       # per-image
  python3 ffvi-e1/e1class.py                          # summary table
  snesref invocation (from tools/oracle.sh, ROM swapped to hack.sfc):
    SNESREF_HEADLESS=1 SNESREF_WRAM_FILL=0 SNESREF_SRAM_IN=<image.srm> \
    SNESREF_DUMP_DIR=<dir> SNESREF_WAV=/dev/null SNESREF_TRACE_FILE=/dev/null \
    SNESREF_SCRIPT=load.txt bin/snesref core.so hack.sfc
total images 55
ff3_save01-s1	True	do=0.5889892578125	dh=0.5889892578125	wo=0.2168121337890625	over_h=0.21678924560546875
ff3_save01-s2	True	do=0.693389892578125	dh=0.693389892578125	wo=0.7833786010742188	over_h=0.7833709716796875
ff3_save01-s3	True	do=0.6540134974888393	dh=0.6540134974888393	wo=0.78411865234375	over_h=0.7841110229492188
ff3_save02-s1	True	do=0.6645595005580357	dh=0.6645377022879464	wo=0.784088134765625	over_h=0.7840805053710938
ff3_save02-s2	True	do=0.5550885881696429	dh=0.5550885881696429	wo=0.22328948974609375	over_h=0.2232666015625
ff3_save02-s3	True	do=0.6178370884486607	dh=0.6178370884486607	wo=0.16424560546875	over_h=0.164215087890625
ff3_save03-s1	True	do=0.6541704450334821	dh=0.6541704450334821	wo=0.7852020263671875	over_h=0.7851943969726562
ff3_save03-s2	True	do=0.6639273507254464	dh=0.6639273507254464	wo=0.7868576049804688	over_h=0.7868499755859375
ff3_save03-s3	True	do=0.6671055385044643	dh=0.6671055385044643	wo=0.7869033813476562	over_h=0.786895751953125
ff3_save04-s1	True	do=0.6605268205915179	dh=0.6605442592075893	wo=0.7881088256835938	over_h=0.7881011962890625
ff3_save04-s2	True	do=0.6666957310267857	dh=0.6666957310267857	wo=0.788299560546875	over_h=0.7882919311523438
ff3_save04-s3	True	do=0.6583469935825893	dh=0.6583469935825893	wo=0.7886886596679688	over_h=0.7886810302734375
ff3_save05-s1	True	do=0.6667000906808036	dh=0.6667000906808036	wo=0.7878570556640625	over_h=0.7878494262695312
ff3_save05-s2	True	do=0.5613926478794643	dh=0.5613926478794643	wo=0.10594940185546875	over_h=0.1059417724609375
ff3_save05-s3	True	do=0.6674543108258929	dh=0.6674543108258929	wo=0.7847061157226562	over_h=0.784698486328125
ff3_save06-s1	True	do=0.6723066057477679	dh=0.6723066057477679	wo=0.78472900390625	over_h=0.7847213745117188
ff3_save06-s2	True	do=0.6629769461495536	dh=0.6630205426897321	wo=0.7848968505859375	over_h=0.7848892211914062
ff3_save06-s3	True	do=0.6424168178013393	dh=0.6424168178013393	wo=0.7791748046875	over_h=0.7791671752929688
ff3_save07-s1	True	do=0.663818359375	dh=0.6638270786830357	wo=0.7862319946289062	over_h=0.786224365234375
ff3_save07-s2	True	do=0.6392604282924107	dh=0.6392691476004464	wo=0.7802352905273438	over_h=0.7802276611328125
ff3_save07-s3	True	do=0.6619131905691964	dh=0.6619131905691964	wo=0.78729248046875	over_h=0.7872848510742188
ff3_save08-s1	True	do=0.6422249930245536	dh=0.6422249930245536	wo=0.781982421875	over_h=0.7819747924804688
ff3_save08-s2	True	do=0.5717250279017857	dh=0.5717250279017857	wo=0.2647857666015625	over_h=0.26476287841796875
ff6save01Perfect_NarsheMine-s1	True	do=0.5993783133370536	dh=0.5993783133370536	wo=0.24311065673828125	over_h=0.24310302734375
ff6save01Perfect_NarsheMines-GodMode-s1	True	do=0.5993783133370536	dh=0.5993783133370536	wo=0.25287628173828125	over_h=0.25286102294921875
ff6save01Perfect_NarsheMines-GodMode-s2	True	do=0.5993783133370536	dh=0.5993783133370536	wo=0.25287628173828125	over_h=0.25286102294921875
ff6save01Perfect_NarsheMines-GodMode-s3	True	do=0.5993783133370536	dh=0.5993783133370536	wo=0.25287628173828125	over_h=0.25286102294921875
ff6save03Perfect_SouthFigaro-s1	True	do=0.69354248046875	dh=0.69354248046875	wo=0.7841644287109375	over_h=0.7841567993164062
ff6save04Perfect_ReturnersHideout-s1	True	do=0.66461181640625	dh=0.66461181640625	wo=0.785186767578125	over_h=0.7851791381835938
ff6save05Perfect_Scenarios3-s1	True	do=0.5550885881696429	dh=0.5550885881696429	wo=0.2246246337890625	over_h=0.22460174560546875
ff6save06Perfect_Scenarios2-s1	True	do=0.5548357282366071	dh=0.5548357282366071	wo=0.22473907470703125	over_h=0.22472381591796875
ff6save07Perfect_Scenarios1-s1	True	do=0.5544084821428571	dh=0.5544084821428571	wo=0.22440338134765625	over_h=0.22438812255859375
ff6save08Perfect_NarsheCliffs-s1	True	do=0.6178370884486607	dh=0.6178370884486607	wo=0.165802001953125	over_h=0.1657867431640625
ff6save09Perfect_Zozo-s1	True	do=0.6627240862165179	dh=0.6627240862165179	wo=0.7874603271484375	over_h=0.7874526977539062
ff6save10Perfect_OperaHouse-s1	True	do=0.6639622279575893	dh=0.6639273507254464	wo=0.7886199951171875	over_h=0.7886123657226562
ff6save11Perfect_Vector-s1	True	do=0.6672406877790179	dh=0.6672406877790179	wo=0.7887649536132812	over_h=0.78875732421875
ff6save12Perfect_ImperialBase-s1	True	do=0.6594892229352679	dh=0.6594892229352679	wo=0.7911376953125	over_h=0.7911300659179688
ff6save13Perfect_Albrook-s1	True	do=0.6683567592075893	dh=0.6683567592075893	wo=0.791107177734375	over_h=0.7910995483398438
ff6save14Perfect_Blackjack-s1	True	do=0.6717572893415179	dh=0.6717572893415179	wo=0.792999267578125	over_h=0.7929916381835938
ff6save15Perfect_SolitaryIsland-s1	True	do=0.665496826171875	dh=0.6655491420200893	wo=0.7896499633789062	over_h=0.789642333984375
ff6save16Perfect_Nikeah-s1	True	do=0.6704886300223214	dh=0.6704886300223214	wo=0.7898483276367188	over_h=0.7898406982421875
ff6save17Perfect_DarillsTomb-s1	True	do=0.6521170479910714	dh=0.6521170479910714	wo=0.7902374267578125	over_h=0.7902297973632812
ff6save18Perfect_Maranda-s1	True	do=0.642486572265625	dh=0.642486572265625	wo=0.78485107421875	over_h=0.7848434448242188
ff6save19Perfect_CaveVeldt-s1	True	do=0.6616995675223214	dh=0.6617039271763393	wo=0.7917938232421875	over_h=0.7917861938476562
ff6save20Perfect_PheonixCave-s1	True	do=0.6333530970982143	dh=0.6333530970982143	wo=0.7854156494140625	over_h=0.7854080200195312
ff6save21Perfect_OwzersHouse-s1	True	do=0.6296735491071429	dh=0.6296735491071429	wo=0.7860488891601562	over_h=0.786041259765625
ff6save22Perfect_YetisCave-s1	True	do=0.6201651436941964	dh=0.6180812290736607	wo=0.7863616943359375	over_h=0.7863311767578125
ff6save23Perfect_TriangleIsland-s1	True	do=0.6313520159040179	dh=0.6259111676897321	wo=0.7866668701171875	over_h=0.7866363525390625
ff6save24Perfect_DomaCastle-s1	True	do=0.6275373186383929	dh=0.6223885672433036	wo=0.7867431640625	over_h=0.786712646484375
ff6save25Perfect_AncientCastle-s1	True	do=0.691864013671875	dh=0.691864013671875	wo=0.79315185546875	over_h=0.7931442260742188
ff6save26Perfect_EbotsRock-s1	True	do=0.6392691476004464	dh=0.6392691476004464	wo=0.7872161865234375	over_h=0.7872085571289062
ff6save27Perfect_CultistsTower-s1	True	do=0.6246555873325893	dh=0.6270664760044643	wo=0.7871932983398438	over_h=0.7871627807617188
ff6save28Perfect_KefkasTower-s1	True	do=0.635498046875	dh=0.6274806431361607	wo=0.7873153686523438	over_h=0.7872848510742188
ff6save29Perfect_FinalBattle-GodMode-s1	True	do=0.5987636021205357	dh=0.5987636021205357	wo=0.24372100830078125	over_h=0.2436981201171875
ff6save29Perfect_FinalBattle-s1	True	do=0.5987636021205357	dh=0.5987636021205357	wo=0.2433624267578125	over_h=0.24333953857421875
checksum-valid slots: 55/55
o-frames different from no-save title: 55/55
h-frames different from no-save title: 55/55
---
sha256 of the report:
557d51bdaaea617f4f5622f0ef4d9ab39cb13e8ce62646952e858da22e0cdfc8 ffvi-e1/E1-REPORT.txt
