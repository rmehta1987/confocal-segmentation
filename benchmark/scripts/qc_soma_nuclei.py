"""QC montage for the soma-gated nucleus step: one panel pair (PC marker, DAPI) per soma.

Usage: python qc_soma_nuclei.py <hole_frac> <method> <crop> <out.png>. Shows, per soma, the
plane where its best candidate is largest (or its largest plane), the soma outline (yellow)
and the candidate (cyan accepted, red rejected) with the status and measurements.
"""
import sys, numpy as np
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1] / 'src'))
from PIL import Image, ImageDraw, ImageFont
from skimage.segmentation import find_boundaries
from scipy import ndimage as ndi
from pilotbench.io import read_ome_tiff, read_labels
from pilotbench.nuclei import SomaNucleusParams, nuclei_in_somata
R='/scratch/midway3/mehta5/confocal_pilot'; hf=float(sys.argv[1]); m=sys.argv[2]; crop=sys.argv[3]; out=sys.argv[4]
v = read_ome_tiff(f'{R}/crops/{crop}/image.ome.tiff').data
pc = v[:, 1]; dapi = v[:, 0]
soma = read_labels(f'{R}/results/{m}/{crop}/soma_mask.tif')
cand = np.zeros(soma.shape, np.int32)
nuc, diag = nuclei_in_somata(pc, soma, (0.45, 0.31074, 0.31074), SomaNucleusParams(hole_frac=hf), candidates_out=cand)
font = ImageFont.load_default(size=13); tiles = []
for d, sl in zip(diag, ndi.find_objects(soma)):
    s = d['soma_id']; ms = soma == s; c = cand == s
    z = int(np.argmax(c.sum(axis=(1, 2)))) if c.any() else int(np.argmax(ms.sum(axis=(1, 2))))
    ys, xs = np.where(ms[z]) if ms[z].any() else np.where(ms.any(0))
    y0, x0 = max(ys.min() - 10, 0), max(xs.min() - 10, 0); y1, x1 = min(ys.max() + 10, 511), min(xs.max() + 10, 511)
    panels = []
    for ch in (pc, dapi):
        p = ch[z, y0:y1, x0:x1].astype(float); lo, hi = np.percentile(p, [1, 99.5])
        a = (np.clip((p - lo) / max(hi - lo, 1), 0, 1) * 255).astype(np.uint8); rgb = np.stack([a] * 3, -1)
        rgb[find_boundaries(ms[z, y0:y1, x0:x1], mode='inner')] = (255, 230, 0)
        rgb[find_boundaries(c[z, y0:y1, x0:x1], mode='inner')] = (0, 230, 255) if d['status'] == 'ok' else (255, 60, 60)
        panels.append(Image.fromarray(rgb).resize(((x1 - x0) * 2, (y1 - y0) * 2), Image.NEAREST))
    w = sum(p.width for p in panels) + 4; h = max(p.height for p in panels) + 34
    T = Image.new('RGB', (max(w, 200), h), 'white'); T.paste(panels[0], (0, 34)); T.paste(panels[1], (panels[0].width + 4, 34))
    dd = ImageDraw.Draw(T); dd.text((2, 2), f"soma {s} z{z}: {d['status']}", fill='black', font=font)
    dd.text((2, 17), f"d {d['max_d_um']:.1f} um, contrast {d['contrast']:.2f}, rim {d['rim_contact']:.2f}", fill='black', font=font)
    tiles.append(T)
ncol = 4; rows = [tiles[i:i + ncol] for i in range(0, len(tiles), ncol)]
W = Image.new('RGB', (max(sum(t.width + 8 for t in r) for r in rows), sum(max(t.height for t in r) + 8 for r in rows) + 30), 'white')
ImageDraw.Draw(W).text((4, 4), f'{m} {crop} hole_frac={hf}: left PC marker, right DAPI; yellow soma, cyan accepted nucleus, red rejected candidate', fill='black', font=font)
y = 30
for r in rows:
    x = 0
    for t in r: W.paste(t, (x, y)); x += t.width + 8
    y += max(t.height for t in r) + 8
W.save(out); print(out)
