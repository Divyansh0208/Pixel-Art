<h1 align="center">ASCII Studio</h1>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.x-3776AB?logoColor=white&logo=python" />
  <img alt="OpenCV" src="https://img.shields.io/badge/OpenCV-Video-5C3EE8?logoColor=white&logo=opencv" />
  <img alt="NumPy" src="https://img.shields.io/badge/NumPy-Arrays-013243?logoColor=white&logo=numpy" />
  <img alt="Pygame" src="https://img.shields.io/badge/Pygame-Desktop_UI-2E7D32?logoColor=white" />
  <img alt="JavaScript" src="https://img.shields.io/badge/JavaScript-ES2020-B8860B?logoColor=white&logo=javascript" />
  <img alt="WebGL" src="https://img.shields.io/badge/WebGL-2.0-990000?logoColor=white&logo=webgl" />
  <img alt="HTML5" src="https://img.shields.io/badge/HTML5-Web_App-E34F26?logoColor=white&logo=html5" />
</p>

<p align="center"><b>Turn your camera or any video into colourful moving text, right in the browser or as a Python desktop app.</b></p>

<p align="center"><a href="https://divyansh0208.github.io/Pixel-Art/">Live demo</a></p>

## Features

- Live camera or uploaded video
- Colour filters and effects
- Adjustable detail, up to 640 characters wide
- Video output up to 4K, photos up to 8K (device permitting)
- Video recording (picture only, no sound)
- Works on phone and desktop (needs WebGL2)

## Run locally

```bash
python -m http.server
```

Open http://localhost:8000. Camera on a phone needs https.

## Desktop app (Python)

```bash
pip install -r requirements.txt
python ascii_video.py
python ascii_video.py eye.mp4 --export out.mp4 --filter cyber
```

## Author

[Divyansh0208](https://github.com/Divyansh0208)