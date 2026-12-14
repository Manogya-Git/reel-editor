# Reel Editor (version 5)

Paste an Instagram link -> your local yt-dlp downloads it -> the video loads into a 9:16 preview
-> upload multiple images/logos -> add & customize multiple text boxes -> drag, freely resize, crop -> Export -> download a 1080x1920 video.

## Run it (one time setup)

1. Install **Python 3.9+** and **ffmpeg** (version 4.3 or newer)
   - Ubuntu/Debian: `sudo apt install ffmpeg`
   - Check: `ffmpeg -version` should print a version
2. Download the `yt-dlp` executable from the [official releases page](https://github.com/yt-dlp/yt-dlp/releases/latest) and put it in this project's root folder, beside `app.py`.
   - **Windows:** download `yt-dlp.exe`.
   - **macOS/Linux:** download the binary for your system, rename it to `yt-dlp`, and make it executable (`chmod +x yt-dlp` on macOS/Linux).
   - Each person should download their own executable; it is platform-specific and is not included in this repository.
3. In the project folder:
   ```
   pip install -r requirements.txt
   python app.py
   ```
4. Open http://127.0.0.1:5000 in Chrome or Edge.

The app finds `yt-dlp.exe` or `yt-dlp` in the project folder or its parent. Downloads go into this project's `work/` folder, one subfolder per link.

## Features

### 🎬 Video Layer
- **Move & Position**: Drag the video container on the stage to position it anywhere. Sliders for Position X and Position Y, or click **Center**.
- **Free Resize**: Drag any of the 8 resize handles on the video box to freely change its width and height independently, or use the **Width**, **Height**, and **Scale / Zoom** sliders.
- **Aspect Ratio Lock / Free Sizing**: Toggle the **Ratio: Locked / Free Sizing** button.
- **Presets**: **Fit Canvas**, **Fill Canvas**, or **↺ Reset Size**.
- **Free Video Crop**: Click **✂️ Free Crop Video** (or double-click the video) to open the interactive cropper with scrubber, presets (Free Crop, Original, 9:16 Reel, 1:1, 4:3, 16:9), and full reset.

### 🖼️ Multiple Images & Logos
- **Multiple Image Upload**: Upload one or multiple images simultaneously via the file selector or by dragging and dropping them into the upload dropzone (PNG, animated GIF, JPG, WebP supported).
- **Multiple Image Layers**: Each uploaded image appears on the stage and in the image layer tray. Click any image on the stage or in the tray to select and edit it.
- **Free Resize**: Drag any of the 8 handles to freely adjust width and height. Toggle **Ratio: Locked / Free Sizing** to scale proportionally or freely.
- **Free Image Crop**: Click **✂️ Free Crop Image** (or double-click an image) to crop it using interactive handles and aspect ratio presets.
- **Delay**: Set an individual delay (in seconds) for each image before it appears in the video.
- **Remove Images**: Remove any image by clicking the red ✕ bubble on its corner, clicking **🗑️ Remove Image**, or pressing `Delete` / `Backspace`.

### ✏️ Text Boxes
- **Add Text Boxes**: Click **➕ Add Text Box** to add one or multiple text boxes to your reel.
- **Text Content**: Type directly into the text box on the stage (inline editing) or use the dedicated multiline textarea in the control card. Text automatically wraps to fit the box width.
- **Freely Resize Text Box**: Drag any of the 8 handles (top, bottom, left, right, and corners) on the text box to adjust its width and height freely. Sliders for width and height are also provided.
- **Edit Text Size**: Adjust text size smoothly with the font size slider (10px to 64px on preview, auto-scaled to 1080p).
- **Edit Text Color**: Choose any color with the color picker, or pick from popular swatches (White, Yellow, Red, Black, Cyan, Lime).
- **Typography & Styling**:
  - Text alignment: Left, Center, Right.
  - Bold toggle (`B`).
  - High-contrast text outline toggle for readability over any video background.
  - Box background styling: Transparent, Dark Translucent, Solid Black, White Translucent, Yellow Banner, Red Banner.
- **Remove Text Box**: Click the red ✕ bubble on the text box, click **🗑️ Remove Text Box**, or press `Delete` / `Backspace`.

### 🎨 Canvas & Export
- Background color selector.
- Export renders video with all multiple images, GIFs, and formatted text boxes using hardware-accelerated ffmpeg.
- Download the final 1080x1920 MP4 file ready for Instagram Reels, YouTube Shorts, or TikTok.
