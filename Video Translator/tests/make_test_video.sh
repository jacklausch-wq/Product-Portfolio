#!/bin/zsh
# Builds a short English test video using macOS text-to-speech. Fully local.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
TEXT="Good morning, everyone. Thank you for joining today's briefing. [[slnc 900]] Over the past week our team finished the new water filtration system and shipped it to the field office. [[slnc 700]] The installation took two days, and the first tests show that the water is now safe to drink. [[slnc 900]] Next, we will train local volunteers so they can maintain the equipment themselves. [[slnc 600]] If you have any questions, please send them to me by Friday. That's all for now."
say -v Samantha -r 175 -o speech.aiff "$TEXT"
ffmpeg -y -loglevel error -f lavfi -i "testsrc2=size=1280x720:rate=30" -i speech.aiff \
  -shortest -c:v libx264 -preset veryfast -pix_fmt yuv420p -c:a aac -b:a 128k sample_en.mp4
rm -f speech.aiff
ffprobe -v error -show_entries format=duration -of csv=p=0 sample_en.mp4
echo "Wrote $DIR/sample_en.mp4"
