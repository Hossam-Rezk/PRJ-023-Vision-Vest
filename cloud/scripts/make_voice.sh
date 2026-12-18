#!/bin/sh
# make_voice.sh - records the dashboard's spoken phrases as small MP3 files (public/voice/*.mp3).
# The dashboard plays these itself, so it speaks on every browser, also where the device has no
# speech voice installed. Needs: espeak-ng, mbrola + mbrola-us2, ffmpeg (apt install espeak-ng mbrola mbrola-us2 ffmpeg).
#   sh cloud/scripts/make_voice.sh
# The phrases must stay the same as PHRASES in public/nav.js (and laptop/settings.py).
set -e
cd "$(dirname "$0")/../public/voice"
say() {   # key, text
  espeak-ng -v mb-us2 -s 160 -g 2 -w "$1.wav" "$2"
  # loud and clear on a phone speaker, peaks kept 1 dB under full scale (no clipping)
  ffmpeg -v error -y -i "$1.wav" -af "loudnorm=I=-14:TP=-1:LRA=7,aresample=22050" -ac 1 -c:a libmp3lame -b:a 48k "$1.mp3"
  rm "$1.wav"
  echo "$1.mp3  $2"
}
say STOP         "Stop. Obstacle ahead."
say LEFT         "Obstacle ahead. Go left."
say RIGHT        "Obstacle ahead. Go right."
say FORWARD      "Path clear."
say SENSOR_LOST  "Distance sensor lost."
say SENSOR_FAULT "Distance sensor fault."
say CAMERA_LOST  "Camera lost."
say BATTERY_LOW  "Battery low. Please charge."
say READY        "Vision Vest ready."
