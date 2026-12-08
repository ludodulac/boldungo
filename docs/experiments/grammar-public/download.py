"""Only the publicly licensed Wikimedia photos listed in photos.json are fetched."""
from pathlib import Path
from urllib.request import urlopen,Request
import argparse,io,json,hashlib
from PIL import Image

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images',type=Path)
    p=parser.parse_args()
    for name,rows in json.loads(Path(__file__).with_name('photos.json').read_text()).items():
        folder=p.images/name
        folder.mkdir(parents=True,exist_ok=True)
        for row in rows:
            dest=folder/(row['id']+'.jpg')
            if not dest.exists():
                for url in (row['thumb_url'],row['image_url']):
                    try:
                        req=Request(url,headers={'User-Agent':'BoldungoPublicTest/1.0 (architectural research)'})
                        with urlopen(req,timeout=25) as f:
                            raw=f.read()
                        im=Image.open(io.BytesIO(raw)).convert('RGB')
                        if url==row['image_url']:
                            im.thumbnail((800,800))
                        im.save(dest,quality=91 if url==row['thumb_url'] else 90)
                        break
                    except (OSError,ValueError):
                        if url==row['image_url']: raise
            actual=hashlib.sha256(dest.read_bytes()).hexdigest()
            if actual!=row['local_jpeg_sha256']:
                print(f'{name}/{dest.name}: image encoding differs from recorded input')

if __name__=='__main__':main()
