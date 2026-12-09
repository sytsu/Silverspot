<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Silverspot (2026-12-09) -->
# FFmpeg 7.1.6

The app links a small LGPL FFmpeg for game media: the WMA family (xWMA and XMA voices for FAudio), MP1/MP2/MP3 and PCM, the Windows
Media Video decoders (WMV1, WMV2, WMV3, VC-1), and the MP3, WAV, MP4/MOV and ASF demuxers. `build/ffmpeg/build.sh` builds it from the
tracked tarball in `build/ffmpeg/src/`. BCD took 7.1.5 from Madeira #607. Silverspot moves it to 7.1.6, released 2026-11-30.

## What changes

Upstream's 7.1 branch has 1317 commits from 7.1.5 to 7.1.6. 131 of them touch the decoders, demuxers and libraries the app builds, some
in parts the configure line leaves out. These matter for games:

| Area | Upstream | What changes |
| --- | --- | --- |
| VC-1 (WMV9 cutscenes) | 2f82643, 8df37d4, eb4a6d5, 6204ff6 | Every bit reader set-up is checked, its error code is kept, and the slice buffer is freed when it fails. Before, a damaged frame read past its buffer or leaked. |
| VC-1 parser | 0f1a046 | The unescape index is reset after a header with complete frames. |
| ASF | ceeb7f9 | Attached images larger than 64 KiB are read again. An earlier length check had refused them. |
| Demuxing | 47686f8, 67bc2d7 | A decoder that fails to open no longer crashes the stream probe; packet durations are checked. |
| MP4/MOV | 245e4b4, 2765c66, a17a411, 9af9432, 20c2717, fc42784, 7b913ef, f1d0969, 59e8461 and more | Fragment (`trun`) index sizes, explicit zero sample sizes, timestamp overflow, track durations of fragmented files, a duplicate `stsd`, and leaks. |
| Resampling, utilities | 79d1125, 2b06eff, cac8cb1, 3ce16ee | Correct function pointer types in the rematrix calls, no signed overflow in rationals, frame errors returned. |

The public headers change only in comments. The app's media code (`build/ntdll-unix/winegstreamer_unixlib_ios.c`,
`wg_parser_av_ios.c`, `winegstreamer_wmv_ios.c`, `winedmo_unixlib_ios.c`) builds against it unchanged.

## The tarball

ffmpeg.org cannot be reached from where this was made. FFmpeg's release tarballs hold the release tag's files without the
`.gitignore` and `.gitattributes` files, plus a `VERSION` file: ffmpeg.org's `ffmpeg-7.1.5.tar.xz` has exactly the files of tag `n7.1.5`
made this way. `tools/make-ffmpeg-tarball.sh 7.1.6 DIR` makes 7.1.6's tarball the same way from upstream's GitHub mirror (sorted
names, owner 0, the tag's commit time, `xz -6`); here it made the same bytes twice. `tools/make-ffmpeg-tarball.sh --verify 7.1.6` checks
that the tracked tarball has exactly the tag's files. The checksum in `build/ffmpeg/src/SHA256SUMS` is this tarball's, not
ffmpeg.org's. Its files are the same.

## Tests

- `tests/host/check-silverspot-ffmpeg-716.py`: the version, checksum, release layout and some of the fixes in the tarball, and every user of the
  tarball and the notices on 7.1.6.
- With a host FFmpeg 7.1.6 built from the tarball: `check-wg-parser.py`, `check-wma-decoder.py`, `check-wmv-asf.py` and `check-vproc.py` pass
  here (the last three against a configured Wine tree with its IDL headers).

## Limits

- Not tried on a device. The iOS build of 7.1.6 runs in `build-ipa.yml` on the owner's Mac; `toolchains/ffmpeg-ios` is cached by the
  checksum, so the first build after this change rebuilds FFmpeg.
- The tarball's bytes are not ffmpeg.org's, so checking it against ffmpeg.org's published checksum fails; compare its files with the tag.
- Only the 7.1 branch. A newer major release was not tried.
