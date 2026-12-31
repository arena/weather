"""Draw the home screen icons: the page's green "go" square. Run by hand, only when the design changes. Needs Pillow."""
from PIL import Image, ImageDraw
big = Image.new("RGB", (2048, 2048), "#2ea565")
r = 440  # the dot stays inside Android's round crop
ImageDraw.Draw(big).ellipse((1024 - r, 1024 - r, 1024 + r, 1024 + r), fill="#06311a")
for size, name in ((180, "apple-touch-icon"), (192, "icon-192"), (512, "icon-512")):
    big.resize((size, size), Image.LANCZOS).save(f"docs/{name}.png", optimize=True)
