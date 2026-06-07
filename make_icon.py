# 将 logo.png 转为 app.ico（一次性）
from PIL import Image
import os

base_dir = os.path.dirname(os.path.abspath(__file__))
logo_path = os.path.join(base_dir, 'icon.png')
ico_path = os.path.join(base_dir, 'resources', 'app.ico')

os.makedirs(os.path.dirname(ico_path), exist_ok=True)
Image.open(logo_path).save(ico_path, format='ICO', sizes=[(16,16),(32,32),(48,48),(256,256)])
print(f"Icon saved: {ico_path}")
