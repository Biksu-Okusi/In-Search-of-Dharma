#!/usr/bin/env python3
"""Master Tuwhiri's 'In search of dharma' audiobook for Author's Republic.

Reads the ten published Part narrations, as served from garydean.id/audio,
and from audio-tuwhiri/tracks/ the opening and appendix of Tuwhiri's edition
(./mk-audio-tuwhiri.sh narrates them) and the opening and closing credits
this edition alone carries (see CREDITS), and writes one file per track to
audio-tuwhiri/authors-republic/, meeting Author's Republic's (ACX-equivalent)
audio requirements:

  - MP3, 192 kbps constant bit rate, 44.1 kHz, mono throughout
  - average level (whole-file RMS) between -23 and -18 dBFS: targets -20.5,
    the middle of the range: synthetic speech has no room tone, so the noise
    floor that held When stuck happens to -22 never binds here
  - sample peaks no higher than -3 dBFS (limiter ceiling -4 dBFS, leaving
    room for the overshoot MP3 encoding adds)
  - 1-5 s of silence at each end: room tone trimmed to 2.0 s, editing
    clicks cut away, short ends padded with silence
  - opening and closing credits as separate files, plus a retail sample;
    both name the voice, to match the narrator field, and the closing
    credits carry nothing but title, author and narrator
  - the dedication in a track of its own: Tuwhiri's opening track reads it
    after the credits, so it is cut out at the pause between them, and the
    opening credits come from a recording of their own

The sources are the existing 24 kHz, ~32 kbps narrations; the 192 kbps
encode meets the format requirement but adds no fidelity. Adapted from
tuwhiri/when-stuck-happens/mk-authors-republic.py (the mastering is the same).

Every output is decoded and re-measured; the report flags any file outside
the requirements, and the exit status is 1 if there is one.
"""
import argparse
import concurrent.futures
import pathlib
import subprocess
import sys
from typing import NamedTuple

import numpy as np

SR = 44100
FRAME = SR // 100           # 10 ms envelope frames
SPEECH_DB = -50.0           # envelope level that counts as sound
SPEECH_RUN = 15             # frames: a run this long (150 ms) is speech
CLICK_GUARD = 30            # frames: sound within 300 ms of speech is speech
EDGE_S = 2.0                # silence kept / padded at each end
FADE_S = 0.02
LIMIT_DB = -4.0
# Room rumble: a third of Chapter 3's quietest room tone is below 80 Hz,
# which alone put its noise floor at -60 after the gain. The voice is well
# above it.
HPF_HZ = 80
BITRATE = '192k'
REQ_RMS = (-23.0, -18.0)
REQ_PEAK = -3.0
REQ_FLOOR = -60.0
REQ_EDGE = (1.0, 5.0)

HERE = pathlib.Path(__file__).resolve().parent.parent
PARTS = pathlib.Path('/var/www/vhosts/garydean.id/html/audio')
TUWHIRI = HERE / 'audio-tuwhiri' / 'tracks'
BOOK = 'In search of dharma'
SUBTITLE = 'What holds a life, a people, a world together?'
AUTHOR = 'Biksu Okusi'
PUBLISHER = 'Tuwhiri'
YEAR = '2026'

# Source, output name, title and keep for each track, in play order: the
# order of mk-audiobook.sh --edition tuwhiri, with the opening split in two
# and both credits this edition's own (see CREDITS). Part titles are the H1s
# of the Part files, with the book's "Part n" made explicit. keep is None
# for the whole file, else a Cuts: the pieces of the source, (start, end) in
# seconds, joined in order.
def part_title(n):
  md = sorted(HERE.glob(f'{n}-*.md'))[0]
  for line in md.read_text().splitlines():
    if line.startswith('# '):
      h1 = line[2:].strip()
      return f'Part {h1}' if h1[:1].isdigit() else h1
  sys.exit(f'no H1 in {md}')


# Cut points were measured on the 10 ms envelope of each source, whose
# decoded length is pinned in `length`: a re-narrated source is a new take
# with new timings, so cut() refuses it rather than cut it in the wrong place.
# end None means the end of the file.
class Cuts(NamedTuple):
  length: float
  pieces: tuple


# The pause after "This book was narrated by an AI voice." in
# 00_Tuwhiri-Presents.mp3 runs from 13.56 to 15.32 s; the dedication follows.
# Author's Republic wants the dedication as a track of its own.
DEDICATION_CUT = 14.44
# CREDITS: Author's Republic lists the narrator as "AI Voice <name>", and the
# credits must match, so both name the voice: "narrated by Charon, an AI
# voice" (Gary, 2026-12-21). Its review of 2026-12-21 also wants the closing
# track to hold only "This has been" + title, author and narrator, so the
# publisher lines are dropped. Both credits are therefore recordings this
# edition alone carries, narrated by hand (best of several takes, checked by
# transcript):
#   gentts -T -O audio-tuwhiri/tracks -- audio-tuwhiri/00-opening-credits.md
#   gentts -T -O audio-tuwhiri/tracks -- audio-tuwhiri/99-closing-credits.md
# The dedication is still cut from 00_Tuwhiri-Presents.mp3, the take Tuwhiri's
# own edition carries; that edition keeps its own credits, unchanged.
OPENING_CREDITS = TUWHIRI / '00_Opening-Credits.mp3'
CLOSING_CREDITS = TUWHIRI / '99_Closing-Credits.mp3'
# The Preface and Coda openings carry the free edition's numbering ("In search
# of dharma. Zero. Preface", audio subtitle "0: Preface"; "Nine. Coda").
# Author's Republic wants each opening to match the book's heading, so the
# number is cut out (Gary, 2026-12-20): "zero" runs 4.89-5.69 s and "Preface"
# starts at 6.05; "nine" runs 5.47-6.52 and "Coda" starts at 6.77. Each cut
# leaves about 1.8 s between the title and the section name.
OPENING = TUWHIRI / '00_Tuwhiri-Presents.mp3'
TRACKS = [
  (OPENING_CREDITS, '00_Opening-credits', 'Opening credits', None),
  (OPENING, '01_Dedication', 'Dedication',
   Cuts(34.560, ((DEDICATION_CUT, None),))),
  (PARTS / '0-in-search-of-dharma.mp3', '02_Preface', part_title(0),
   Cuts(1677.146, ((0.0, 4.80), (5.85, None)))),
] + [
  (PARTS / f'{n}-in-search-of-dharma.mp3', f'{n + 2:02d}_Part-{n}',
   part_title(n), None) for n in range(1, 9)
] + [
  (PARTS / '9-in-search-of-dharma.mp3', '11_Coda', part_title(9),
   Cuts(622.754, ((0.0, 5.06), (6.64, None)))),
  (TUWHIRI / '11_Appendix.mp3', '12_Appendix',
   'Appendix: Dharmas: the better ones', None),
  (CLOSING_CREDITS, '13_Closing-credits', 'Closing credits', None),
]
# A cut point must sit where the 10 ms envelope stays under CUT_DB for
# CUT_GUARD_S each side: breath level, 30 dB under speech. Joins are faded.
CUT_DB = -40.0
CUT_GUARD_S = 0.05
JOIN_FADE_S = 0.01


def decode(path):
  out = subprocess.run(
    ['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(SR),
     '-f', 'f32le', '-'], capture_output=True, check=True).stdout
  return np.frombuffer(out, dtype=np.float32).copy()


def to_db(v):
  return 20.0 * np.log10(max(float(v), 1e-12))


def rms_db(x):
  acc = 0.0
  for i in range(0, len(x), 1 << 20):
    c = x[i:i + (1 << 20)].astype(np.float64)
    acc += float(np.dot(c, c))
  return to_db(np.sqrt(acc / max(len(x), 1)))


def envelope_db(x):
  n = len(x) // FRAME
  fr = x[:n * FRAME].reshape(n, FRAME)
  return 20.0 * np.log10(np.maximum(np.sqrt(np.mean(fr * fr, axis=1)), 1e-12))


def speech_frames(env):
  """First and last frame (exclusive) of speech, by the run rule."""
  loud = env > SPEECH_DB
  first = last = None
  run = 0
  for i, v in enumerate(loud):
    run = run + 1 if v else 0
    if run == SPEECH_RUN:
      first = i - SPEECH_RUN + 1
      break
  run = 0
  for i in range(len(loud) - 1, -1, -1):
    run = run + 1 if loud[i] else 0
    if run == SPEECH_RUN:
      last = i + SPEECH_RUN
      break
  if first is None:
    raise ValueError('no speech found')
  return first, last


def trim(x, edge_s=EDGE_S):
  """Speech with edge_s of clean room tone each side, clicks cut away."""
  env = envelope_db(x)
  first, last = speech_frames(env)
  edge = int(edge_s * 100)
  loud = env > SPEECH_DB

  start = max(0, first - edge)
  for i in range(first - CLICK_GUARD - 1, start - 1, -1):
    if loud[i]:
      start = i + 1
      break
  end = min(len(env), last + edge)
  for i in range(last + CLICK_GUARD, end):
    if loud[i]:
      end = i
      break

  y = x[start * FRAME:end * FRAME].copy()
  fade = int(FADE_S * SR)
  ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
  y[:fade] *= ramp
  y[-fade:] *= ramp[::-1]
  head_pad = max(0, edge - (first - start)) * FRAME
  tail_pad = max(0, edge - (end - last)) * FRAME
  return np.concatenate([np.zeros(head_pad, np.float32), y,
                         np.zeros(tail_pad, np.float32)])


def master(x, gain_db):
  """80 Hz high-pass, gain, then a look-ahead limiter at LIMIT_DB."""
  lim = 10 ** (LIMIT_DB / 20)
  out = subprocess.run(
    ['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1',
     '-i', 'pipe:', '-af',
     f'highpass=f={HPF_HZ},volume={gain_db:.2f}dB,'
     f'alimiter=limit={lim:.4f}:attack=5:release=50:level=disabled'
     ':latency=1',
     '-f', 'f32le', '-'], input=x.tobytes(), capture_output=True,
    check=True).stdout
  return np.frombuffer(out, dtype=np.float32).copy()


def encode(x, path, title, track_no, total):
  meta = {
    'title': title, 'album': f'{BOOK}: {SUBTITLE}', 'artist': AUTHOR,
    'album_artist': AUTHOR, 'composer': AUTHOR, 'publisher': PUBLISHER,
    'date': YEAR, 'genre': 'Audiobook', 'track': f'{track_no}/{total}',
  }
  cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR),
         '-ac', '1', '-i', 'pipe:', '-c:a', 'libmp3lame', '-b:a', BITRATE,
         '-ar', str(SR), '-ac', '1', '-id3v2_version', '3']
  for k, v in meta.items():
    cmd += ['-metadata', f'{k}={v}']
  subprocess.run(cmd + [str(path)], input=x.tobytes(), check=True)


def measure(path):
  x = decode(path)
  win = SR // 2
  n = len(x) // win
  w = np.sqrt(np.mean(x[:n * win].reshape(n, win).astype(np.float64) ** 2,
                      axis=1))
  w = w[w > 1e-7]
  env = envelope_db(x)
  first, last = speech_frames(env)
  probe = subprocess.run(
    ['ffprobe', '-v', 'error', '-show_entries',
     'stream=bit_rate,sample_rate,channels', '-of', 'csv=p=0', str(path)],
    capture_output=True, text=True, check=True).stdout.strip()
  return {
    'dur': len(x) / SR, 'rms': rms_db(x), 'peak': to_db(np.abs(x).max()),
    'floor': to_db(w.min()) if len(w) else -999.0,
    'head': first / 100, 'tail': (len(env) - last) / 100,
    'size': path.stat().st_size, 'probe': probe,
  }


def cut(x, keep, src):
  """The kept pieces of x, joined with short fades; every cut point checked
  to fall in a pause of the source it was measured on."""
  if keep is None:
    return x
  if abs(len(x) / SR - keep.length) > 0.01:
    raise ValueError(f'{src.name} runs {len(x) / SR:.3f} s, not the '
                     f'{keep.length:.3f} s its cuts were measured on')
  env = envelope_db(x)
  guard = int(CUT_GUARD_S * 100)
  fade = int(JOIN_FADE_S * SR)
  ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
  out = []
  for start, end in keep.pieces:
    for t in (start, end):
      if t is None or t == 0.0:
        continue
      i = int(round(t * 100))
      if i - guard < 0 or i + guard > len(env) or \
          (env[i - guard:i + guard + 1] > CUT_DB).any():
        raise ValueError(f'{src.name}: cut at {t} s is not in a pause')
    a = int(start * SR)
    b = len(x) if end is None else int(end * SR)
    piece = x[a:b].copy()
    if start:
      piece[:fade] *= ramp
    if end is not None:
      piece[-fade:] *= ramp[::-1]
    out.append(piece)
  return np.concatenate(out)


def process(job):
  src, stem, title, keep, track_no, total, outdir, target, edge_s = job
  x = trim(cut(decode(src), keep, src), edge_s)
  gain = target - rms_db(x)
  for _ in range(3):
    y = master(x, gain)
    err = target - rms_db(y)
    if abs(err) < 0.1:
      break
    gain += err
  out = outdir / f'{stem}.mp3'
  encode(y, out, title, track_no, total)
  return stem, y, gain


def sample_from(y, length_s, edge_s=EDGE_S):
  """About length_s of y from the start, cut in a pause, faded out."""
  env = envelope_db(y)
  first, _ = speech_frames(env)
  want = first + int(length_s * 100)
  quiet = env < SPEECH_DB
  best = None
  for i in range(want - 2000, want + 2000):
    if 0 <= i - 25 and i + 25 < len(env) and quiet[i - 25:i + 25].all():
      if best is None or abs(i - want) < abs(best - want):
        best = i
  if best is None:
    raise ValueError('no pause near the sample length')
  z = y[:best * FRAME].copy()
  fade = int(0.3 * SR)
  z[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
  # The cut falls in a pause, which already counts toward the tail: pad
  # only up to edge_s of silence after the last speech, as measure() sees it.
  env_z = envelope_db(z)
  _, last = speech_frames(env_z)
  quiet_s = (len(env_z) - last) / 100
  pad = max(0.0, edge_s - quiet_s)
  return np.concatenate([z, np.zeros(int(pad * SR), np.float32)])


def check(m, req_edge=REQ_EDGE):
  bad = []
  if not REQ_RMS[0] <= m['rms'] <= REQ_RMS[1]:
    bad.append('rms')
  if m['peak'] > REQ_PEAK:
    bad.append('peak')
  if m['floor'] > REQ_FLOOR:
    bad.append('floor')
  for k in ('head', 'tail'):
    if not req_edge[0] <= m[k] <= req_edge[1]:
      bad.append(k)
  if m['dur'] > 119 * 60 or m['size'] > 170_000_000:
    bad.append('length')
  if m['probe'] != f'{SR},1,192000':
    bad.append('format')
  return bad


def main():
  ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  ap.add_argument('-o', '--outdir',
                  default=str(HERE / 'audio-tuwhiri' / 'authors-republic'))
  ap.add_argument('-r', '--rms', type=float, default=-20.5,
                  help='target whole-file RMS, dBFS (default -20.5)')
  ap.add_argument('-s', '--sample-track', default='03_Part-1',
                  help='output stem the sample is cut from')
  ap.add_argument('-l', '--sample-length', type=float, default=180.0,
                  help='approximate sample length, seconds (default 180)')
  ap.add_argument('-j', '--jobs', type=int, default=4)
  ap.add_argument('-e', '--edge', type=float, default=EDGE_S,
                  help=f'silence kept at each end, seconds (default {EDGE_S})')
  ap.add_argument('-E', '--edge-range', type=float, nargs=2,
                  default=list(REQ_EDGE), metavar=('MIN', 'MAX'),
                  help='allowed silence at each end, seconds (default '
                       f'{REQ_EDGE[0]} {REQ_EDGE[1]})')
  args = ap.parse_args()
  req_edge = tuple(args.edge_range)
  if not req_edge[0] <= args.edge <= req_edge[1]:
    sys.exit(f'--edge {args.edge} lies outside --edge-range {req_edge}')

  outdir = pathlib.Path(args.outdir)
  outdir.mkdir(parents=True, exist_ok=True)
  for src, *_ in TRACKS:
    if not src.is_file():
      sys.exit(f'missing source track {src}')

  total = len(TRACKS)
  jobs = [(src, stem, title, keep, i + 1, total, outdir, args.rms, args.edge)
          for i, (src, stem, title, keep) in enumerate(TRACKS)]
  gains = {}
  sample_y = None
  with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
    for stem, y, gain in pool.map(process, jobs):
      gains[stem] = gain
      if stem == args.sample_track:
        sample_y = y
      print(f'mastered {stem} (gain {gain:+.2f} dB)', file=sys.stderr)
  if sample_y is None:
    sys.exit(f'no track {args.sample_track} for the sample')
  sample = outdir / 'In-Search-of-Dharma_sample.mp3'
  encode(sample_from(sample_y, args.sample_length, args.edge), sample,
         'Sample', 1, 1)

  print(f"{'file':32} {'dur':>7} {'RMS':>6} {'peak':>6} {'floor':>6} "
        f"{'head':>5} {'tail':>5} {'gain':>6}  status")
  failed = 0
  for path in sorted(outdir.glob('*.mp3')):
    m = measure(path)
    bad = check(m, req_edge)
    if path == sample and 'tail' in bad and m['tail'] <= req_edge[1]:
      bad.remove('tail')
    if path == sample and not 60 <= m['dur'] <= 300:
      bad.append('length')
    failed += bool(bad)
    gain = gains.get(path.stem)
    gtxt = f'{gain:+6.2f}' if gain is not None else '     -'
    print(f"{path.name:32} {m['dur'] / 60:6.2f}m {m['rms']:6.1f} "
          f"{m['peak']:6.1f} {m['floor']:6.1f} {m['head']:5.1f} "
          f"{m['tail']:5.1f} {gtxt}  {'FAIL ' + ','.join(bad) if bad else 'ok'}")
  sys.exit(1 if failed else 0)


if __name__ == '__main__':
  main()
#fin
