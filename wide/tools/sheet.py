"""sheet.py OUT.png img... - contact sheet (each frame: both screens stacked), 8 per row, half size, frame number labels."""
import sys
from PIL import Image, ImageDraw
fs = sys.argv[2:]; ims = [Image.open(f).resize((128, 192)) for f in fs]; cols = min(8, len(ims)); rows = (len(ims) + cols - 1) // cols
s = Image.new('RGB', (cols * 130, rows * 206), (40, 40, 40)); d = ImageDraw.Draw(s)
for i, (f, im) in enumerate(zip(fs, ims)):
    x, y = (i % cols) * 130, (i // cols) * 206; s.paste(im, (x, y)); d.text((x + 2, y + 193), f.split('/')[-1][:-4], fill=(255, 255, 0))
s.save(sys.argv[1])
