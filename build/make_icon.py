from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out_dir = Path(r"c:\Users\semia\Documents\antigravity\excited-tesla\social_report_studio\frontend\assets")
out_dir.mkdir(parents=True, exist_ok=True)

size = 256
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# Rounded navy-to-teal emblem background
d.rounded_rectangle([8, 8, size - 8, size - 8], radius=54, fill=(11, 61, 92, 255))
# Mini bar chart accent bars inside
bars = [(56, 152, 84, 198, (56, 189, 248, 255)),
        (102, 114, 130, 198, (255, 255, 255, 255)),
        (148, 76, 176, 198, (224, 122, 47, 255)),
        (194, 130, 222, 198, (42, 157, 143, 255))]
for x0, y0, x1, y1, col in bars:
    d.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=col)

# Top accent stripe
d.rounded_rectangle([52, 44, 204, 58], radius=7, fill=(255, 255, 255, 220))

img.save(out_dir / "icon.png")
img.save(out_dir / "icon.ico", format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("Created icon.png and icon.ico")
