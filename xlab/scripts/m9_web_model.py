#!/usr/bin/env python3
"""Make the web copies of the 3D camera body for the support page.

Input: the GLB that Tripo exports (meshopt-compressed geometry, three JPEG textures: normal,
base colour, metal/roughness). The geometry is kept byte for byte; only the three pictures are
resized and re-encoded, because they are most of the file:

    hd   base colour 2048, normal 2048, metal/roughness 1024   (computers)
    sd   base colour 1024, normal 1024, metal/roughness 512    (phones)

Also cuts the camera out of the enlarged back photo (the picture shown before the model has
loaded and to people who asked for less motion), and makes the two "skins": the back photo, moved
sideways in strips until its screen, keys and labels sit where the model has them, and the front
photo, which already fits. The page colours the model's back and front with the skins, so the
lettering and the edges there are the photos' own.

    python3 scripts/m9_web_model.py --glb output/web_support/m9_3d/tripo/m9_tripo35_mv_4k_meshopt.glb \
        --back output/web_support/m9_3d/tripo/back_upscaled.jpg \
        --front output/web_support/m9_3d/tripo/front_upscaled.jpg --out output/web_support/media3d --version 1
"""
import argparse
import io
import json
import struct
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

# The model's own colours are seen only on the top, the bottom and the ends (the back and the
# front wear the photos), so its base colour does not need the full 4096.
VARIANTS = {'hd': {'base': (2048, 86), 'normal': (2048, 88), 'mr': (1024, 84)},
            'sd': {'base': (1024, 86), 'normal': (1024, 88), 'mr': (512, 84)}}
# Back-face space: the cut-out back photo at 1600 x 901. The generated body squeezes its middle a
# little: the same thing sits at a slightly different x on the model than in the photo. Measured
# on the labels, the rim of the glass, the MENU key and the pad (model x, photo x):
ALIGN = [(0, 0), (313, 303), (418, 408), (994, 1006), (1076, 1088), (1190, 1208), (1266, 1288), (1600, 1600)]
SKINS = {'hd': 3072, 'sd': 2048}
SKIN_GROUND = (14, 15, 16)
# The front photo fits the model as it is, apart from sitting this much lower (of 901).
FRONT_DROP = 3


def read_glb(path):
    blob = Path(path).read_bytes()
    magic, version, _ = struct.unpack('<4sII', blob[:12])
    assert magic == b'glTF' and version == 2, 'not a GLB 2 file'
    json_len, json_type = struct.unpack('<I4s', blob[12:20])
    assert json_type == b'JSON'
    doc = json.loads(blob[20:20 + json_len])
    start = 20 + json_len
    bin_len, bin_type = struct.unpack('<I4s', blob[start:start + 8])
    assert bin_type == b'BIN\x00'
    return doc, blob[start + 8:start + 8 + bin_len]


def roles(doc):
    """image index -> base / normal / mr, from the one material"""
    assert len(doc['materials']) == 1, 'one material expected'
    material = doc['materials'][0]
    source = lambda ref: doc['textures'][ref['index']]['source']
    return {source(material['pbrMetallicRoughness']['baseColorTexture']): 'base',
            source(material['normalTexture']): 'normal',
            source(material['pbrMetallicRoughness']['metallicRoughnessTexture']): 'mr'}


def repack(doc, data, variant):
    doc = json.loads(json.dumps(doc))
    role = roles(doc)
    # every stretch of buffer 0 that something points at: (offset, length, where the offset is kept, new bytes)
    parts = []
    image_of = {image['bufferView']: index for index, image in enumerate(doc['images'])}
    for index, view in enumerate(doc['bufferViews']):
        packed = view.get('extensions', {}).get('EXT_meshopt_compression')
        if packed is not None:
            assert packed['buffer'] == 0
            parts.append((packed['byteOffset'], packed['byteLength'], packed, None))
        elif view['buffer'] == 0:
            assert index in image_of, 'plain data in buffer 0 that is not a picture'
            size, quality = VARIANTS[variant][role[image_of[index]]]
            picture = Image.open(io.BytesIO(data[view.get('byteOffset', 0):view.get('byteOffset', 0) + view['byteLength']])).convert('RGB')
            if picture.size[0] != size:
                picture = picture.resize((size, size), Image.LANCZOS)
            out = io.BytesIO()
            picture.save(out, 'JPEG', quality=quality, optimize=True, progressive=True, subsampling=0 if role[image_of[index]] == 'normal' else 2)
            doc['images'][image_of[index]]['mimeType'] = 'image/jpeg'
            parts.append((view.get('byteOffset', 0), view['byteLength'], view, out.getvalue()))
    parts.sort(key=lambda part: part[0])
    body = bytearray()
    for offset, length, holder, new in parts:
        body += b'\x00' * (-len(body) % 4)
        holder['byteOffset'] = len(body)
        chunk = new if new is not None else data[offset:offset + length]
        holder['byteLength'] = len(chunk)
        body += chunk
    body += b'\x00' * (-len(body) % 4)
    doc['buffers'][0]['byteLength'] = len(body)
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(body)
    return struct.pack('<4sII', b'glTF', 2, total) + struct.pack('<I4s', len(text), b'JSON') + text + struct.pack('<I4s', len(body), b'BIN\x00') + bytes(body)


def cut_out(path):
    """the camera without the white studio background, cropped to its own outline"""
    photo = Image.open(path).convert('RGB')
    width, height = photo.size
    red, green, blue = photo.split()
    white = ImageChops.darker(ImageChops.darker(red, green), blue).point(lambda value: 255 if value > 236 else 0)
    field = Image.new('L', (width + 2, height + 2), 255)
    field.paste(white, (1, 1))
    ImageDraw.floodfill(field, (0, 0), 128)                       # the white that touches the border
    outline = lambda: field.crop((1, 1, width + 1, height + 1)).point(lambda value: 0 if value == 128 else 255)
    box = outline().getbbox()
    # the holes of the two strap lugs show the background too: at the outline's two ends, 39% down
    span, tall = box[2] - box[0], box[3] - box[1]
    for x0 in (box[0], box[2] - round(span * .03)):
        for x in range(x0, x0 + round(span * .03), 5):
            for y in range(box[1] + round(tall * .36), box[1] + round(tall * .43), 5):
                if field.getpixel((x + 1, y + 1)) == 255:
                    ImageDraw.floodfill(field, (x + 1, y + 1), 128)
    body = outline()
    alpha = body.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.6))
    photo = photo.convert('RGBA')
    photo.putalpha(alpha)
    return photo.crop(box), field, box


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument('--glb', required=True)
    args.add_argument('--back', required=True, help='the enlarged back photo on white')
    args.add_argument('--cut', help='a cut-out made earlier (PNG with alpha); skips the cutting')
    args.add_argument('--front', help='the enlarged front photo on white; makes the skin of the front')
    args.add_argument('--front-cut', help='a cut-out of the front made earlier (PNG with alpha)')
    args.add_argument('--out', required=True)
    args.add_argument('--version', default='1')
    args = args.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {}

    doc, data = read_glb(args.glb)
    for variant in VARIANTS:
        name = f'm9-body-{variant}-{args.version}.glb'
        blob = repack(doc, data, variant)
        (out / name).write_bytes(blob)
        check, _ = read_glb(out / name)
        assert check['buffers'][0]['byteLength'] and len(check['images']) == 3
        report[name] = len(blob)

    cut = Image.open(args.cut).convert('RGBA') if args.cut else cut_out(args.back)[0]
    for width in (1600, 2400):
        name = f'm9-back-{args.version}-{width}.webp'
        cut.resize((width, round(cut.size[1] * width / cut.size[0])), Image.LANCZOS).save(out / name, quality=84, method=6)
        report[name] = (out / name).stat().st_size

    # the skin of the back: strips of the photo, each stretched to the model's place for it
    ground = Image.new('RGB', cut.size, SKIN_GROUND)
    ground.paste(cut, (0, 0), cut)
    scale = cut.size[0] / 1600
    for variant, width in SKINS.items():
        height = round(cut.size[1] * width / cut.size[0])
        strips = []
        for (m0, p0), (m1, p1) in zip(ALIGN, ALIGN[1:]):
            target = (round(m0 / 1600 * width), 0, round(m1 / 1600 * width), height)
            source = (p0 * scale, 0, p0 * scale, cut.size[1], p1 * scale, cut.size[1], p1 * scale, 0)
            strips.append((target, source))
        skin = ground.transform((width, height), Image.MESH, strips, Image.BICUBIC)
        name = f'm9-skin-back-{variant}-{args.version}.jpg'
        skin.save(out / name, 'JPEG', quality=88, optimize=True, progressive=True)
        report[name] = (out / name).stat().st_size

    # the skin of the front: the photo stretched to the model's outline
    if args.front or args.front_cut:
        front = Image.open(args.front_cut).convert('RGBA') if args.front_cut else cut_out(args.front)[0]
        ground = Image.new('RGB', front.size, SKIN_GROUND)
        ground.paste(front, (0, 0), front)
        drop = FRONT_DROP / 901 * front.size[1]
        for variant, width in SKINS.items():
            height = round(front.size[1] * width / front.size[0])
            skin = ground.transform((width, height), Image.EXTENT, (0, drop, front.size[0], front.size[1] + drop), Image.BICUBIC, fillcolor=SKIN_GROUND)
            name = f'm9-skin-front-{variant}-{args.version}.jpg'
            skin.save(out / name, 'JPEG', quality=88, optimize=True, progressive=True)
            report[name] = (out / name).stat().st_size

    for name, size in report.items():
        print(f'{size:>9}  {name}')
    (out / f'report-{args.version}.json').write_text(json.dumps(report, indent=1) + '\n')


if __name__ == '__main__':
    main()
