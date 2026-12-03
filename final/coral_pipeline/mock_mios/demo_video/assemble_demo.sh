#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
HERE="$ROOT/coral_pipeline/mock_mios/demo_video"
SOURCE="$ROOT/coral_pipeline/mock_mios/insert_blocking_precondition_pybullet_smooth_clean_run.mp4"
FONT="/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
BOLD="/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
COMMON=(-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -r 30 -an)

cd "$HERE"

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=6" \
  -vf "drawtext=fontfile=${BOLD}:text='BTCause':fontcolor=black:fontsize=100:x=(w-text_w)/2:y=370,\
drawtext=fontfile=${FONT}:text='Causal Diagnosis of Behavior Tree Failures':fontcolor=black:fontsize=56:x=(w-text_w)/2:y=520" \
  "${COMMON[@]}" -t 6 -y segment_01_title.mp4

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=12" -loop 1 -i hero_crop_1_failure.png \
  -filter_complex "[1:v]scale=1500:-2[panel];[0:v][panel]overlay=(W-w)/2:270,\
drawtext=fontfile=${BOLD}:text='1. It failed':fontcolor=black:fontsize=68:x=(w-text_w)/2:y=105[v]" \
  -map "[v]" "${COMMON[@]}" -t 12 -y segment_02_failure.mp4

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=18" -loop 1 -i hero_crop_2_diagnosis.png \
  -filter_complex "[1:v]scale=-2:650[panel];[0:v][panel]overlay=(W-w)/2:260,\
drawtext=fontfile=${BOLD}:text='2. BTCause diagnosed and suggested a fix':fontcolor=black:fontsize=58:x=(w-text_w)/2:y=95[v]" \
  -map "[v]" "${COMMON[@]}" -t 18 -y segment_03_diagnosis.mp4

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=12" -loop 1 -i hero_crop_3_repair.png \
  -filter_complex "[1:v]scale=1500:-2[panel];[0:v][panel]overlay=(W-w)/2:275,\
drawtext=fontfile=${BOLD}:text='3. KIOS repaired it':fontcolor=black:fontsize=68:x=(w-text_w)/2:y=105[v]" \
  -map "[v]" "${COMMON[@]}" -t 12 -y segment_04_repair.mp4

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=3" \
  -vf "drawtext=fontfile=${BOLD}:text='4. It worked':fontcolor=black:fontsize=88:x=(w-text_w)/2:y=370,\
drawtext=fontfile=${FONT}:text='Real repair, real physics simulation\\:':fontcolor=black:fontsize=54:x=(w-text_w)/2:y=530" \
  "${COMMON[@]}" -t 3 -y segment_05_worked.mp4

ffmpeg -hide_banner -loglevel error -ss 1.25 -t 10.55 -i "$SOURCE" \
  -vf "scale=-2:1080,pad=1920:1080:(ow-iw)/2:0:white" \
  "${COMMON[@]}" -y segment_06_simulation.mp4

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=7" \
  -vf "drawtext=fontfile=${BOLD}:text='Result\\: SUCCESS':fontcolor=black:fontsize=82:x=(w-text_w)/2:y=315,\
drawtext=fontfile=${FONT}:text='Bulb seated 0.02 m from base':fontcolor=black:fontsize=54:x=(w-text_w)/2:y=480,\
drawtext=fontfile=${FONT}:text='Gripper released, arm retreated':fontcolor=black:fontsize=54:x=(w-text_w)/2:y=575" \
  "${COMMON[@]}" -t 7 -y segment_07_result.mp4

ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "color=c=white:s=1920x1080:r=30:d=10" \
  -vf "drawtext=fontfile=${FONT}:text='This demonstrates the diagnosis-guided repair loop':fontcolor=black:fontsize=50:x=(w-text_w)/2:y=350,\
drawtext=fontfile=${FONT}:text='driving a real physics simulator end to end\\:':fontcolor=black:fontsize=50:x=(w-text_w)/2:y=430,\
drawtext=fontfile=${FONT}:text='a bridge and kinematics proof, not a validated':fontcolor=black:fontsize=50:x=(w-text_w)/2:y=510,\
drawtext=fontfile=${FONT}:text='physical insertion.':fontcolor=black:fontsize=50:x=(w-text_w)/2:y=590" \
  "${COMMON[@]}" -t 10 -y segment_08_scope.mp4

cat > concat.txt <<'EOF'
file 'segment_01_title.mp4'
file 'segment_02_failure.mp4'
file 'segment_03_diagnosis.mp4'
file 'segment_04_repair.mp4'
file 'segment_05_worked.mp4'
file 'segment_06_simulation.mp4'
file 'segment_07_result.mp4'
file 'segment_08_scope.mp4'
EOF

ffmpeg -hide_banner -loglevel error -f concat -safe 1 -i concat.txt \
  -c copy -map_metadata -1 -metadata title="BTCause Repair Loop Demo" \
  -movflags +faststart -y btcause_repair_loop_demo_anonymous.mp4
