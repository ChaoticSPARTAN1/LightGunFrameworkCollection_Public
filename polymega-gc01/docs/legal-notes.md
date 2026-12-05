# Legal notes (not legal advice)

Written 2026-12-04 for the planned public release. This is a checklist of what was
looked at and what remains a judgement call for the author. It is not a lawyer's
opinion; for anything commercial, get one.

## Summary

| Area | Finding |
|---|---|
| Our code | All original. Nothing copied from Sinden, Polymega, Open Raven or any game |
| Licence | MIT: free for anyone to use, change and sell, as long as the copyright line (the author's credit) stays |
| Third-party code shipped | None in the source. The packaged Windows app carries Python, NumPy, OpenCV and Tcl/Tk unchanged; their licences are listed in `THIRD_PARTY_NOTICES.md` next to the .exe |
| Proprietary files shipped | None: no firmware, no vendor software, no ROMs, no game data |
| Secrets, keys, personal data | None found; an automated scan is repeated before each release |
| Trademarks | Names used only to say what the code works with. Disclaimer in the README |
| Patents | Sinden holds a patent on the border-and-camera method. Author's decision: publish, with a clear statement that the project is independent and grants no patent rights. See below |

## How the protocol was learned

- USB descriptors were read with standard operating-system calls. Descriptors are
  what a device announces to any host.
- The serial protocol was found by sending bytes to the author's own gun and reading
  the replies. No firmware was read out, no vendor software was run, disassembled or
  monitored, and nothing was decrypted or bypassed: the gun answers input-state
  requests without any authentication.
- Reverse engineering a device you own for interoperability, without circumventing a
  protection measure, is the low-risk kind. No end-user licence was accepted for any
  vendor software in the course of this work (the Polymega App was not installed).
- Facts about retail Sinden guns in `docs/research.md` come from public sources that
  are cited there. Retail Sinden firmware uses a challenge-response with embedded
  secrets; this project does not contain, need or reproduce those.

## Patent

Sinden Technology holds patents on the method this kind of gun uses: a camera in
the gun, a border drawn on the display, and working out the aim point from how the
border appears to the camera (for example US 11,314,339 B2; related
filings in other countries were not searched). Publishing source code is not automatically
infringement, but making and using an implementation of a patented method can be,
depending on the country, the claims and the circumstances.

Points that lower the risk, none of which settles it:

- The GC01 is hardware Playmaji sells under licence from Sinden, and this software
  only makes that licensed hardware usable with another host. Whether the licence
  that comes with the hardware covers third-party host software is not something
  these notes can answer.
- The release is free, non-commercial and hobbyist.
- The code was written independently from the published idea, not from Sinden's software.

Three options were considered, from most to least cautious:

1. Ask Sinden Technology (and/or Playmaji) for a written OK before publishing.
2. Publish with a clear notice that the border-tracking method may be covered by
   third-party patents, that no patent licence is granted or implied, and that the
   project is for owners of licensed Sinden-technology hardware. The MIT licence
   grants copyright permissions only.
3. Publish as is.

**Decision, 2026-12-04: option 2.** The project is published, and it
states prominently (top of the README, the launcher window, the collection's README)
that it is independent: not associated with, authorised by or endorsed by Playmaji
(Polymega) or Sinden Technology, and that its licence grants no rights in anyone
else's patents or trademarks. This statement does not remove the patent question;
it makes clear what the project is and is not. Option 1 remains the thing to do if
there is ever a plan to charge money or bundle this with hardware.

## Trademarks

Polymega (Playmaji), Sinden (Sinden Technology), Halo and Fireteam Raven (Microsoft
and its licensees), Steam, Steam Deck and SteamOS (Valve), NES and Zapper
(Nintendo), Sega and 32X (Sega) are other people's marks. They appear only to
describe compatibility. Rules to keep following:

- No logos, box art, fonts or product photos from those companies.
- Project and repository names should not suggest an official product. "… for the
  Polymega GC01" is descriptive; "Polymega Light Gun Driver" as a brand is not ideal.
- Keep the "not affiliated" sentence in the top-level README.

## Open Raven

- Open Raven is MIT-licensed. This project ships none of its code. The proposed
  patch in `openraven/` is a change to their code and would be contributed under
  their MIT licence through a pull request. The unchanged context lines inside
  the patch file are Open Raven's, copyright its authors, under that MIT licence.
- The game itself is commercial. Open Raven requires the player to supply the game
  archive. This release does not include game files, link to them or say where
  to obtain them.
- Screen recordings of gameplay posted publicly are the usual fan-video grey area;
  that is separate from the code release.

## The other two projects in the collection (NES, Sega 32X)

They are covered by the collection's own legal notes, `docs/legal-notes.md` at the
top of the collection.

## Privacy

- `captures/` holds camera frames of a private room and logs that name the test
  unit. It is excluded from the release and from version control.
- The gun's serial number and the PC's device instance id were removed from the
  published USB dump.
- No names, e-mail addresses or user-folder paths are in the release copy; the
  release check looks for them every time.

## Decisions

All made on 2026-12-04:

1. Patent: option 2 above (publish with the independence statement).
2. Credit name in `LICENSE`: `ChaoticSPARTAN1`.
3. Repository name: `LightGunFrameworkCollection_Public`.
4. Demo ROMs: the NES and the 32X demo ROM are shipped (see the collection's own
   legal notes for the 32X start-up block). The PicoDrive change is shipped as a
   stand-alone patch with build instructions; no emulator, BIOS or Sega file is shipped.
