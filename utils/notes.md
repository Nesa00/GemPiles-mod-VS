winget install Gyan.FFmpeg
py utils/video-convert.py -i demo.mp4 -o demo.webp

# for vintage story mod db
py utils/video-convert.py -i demo.mp4 -o demo.webp -t 3 

py utils/gen-piles.py 829845863