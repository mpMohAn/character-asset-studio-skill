"""Deterministic visual QA metrics for raster assets (Pillow + stdlib only)."""
from __future__ import annotations

import math
from statistics import median

from PIL import Image, ImageChops, ImageDraw, ImageStat, ImageFilter


def matte_candidates(image):
    """Find contrasting fringe pixels within four pixels of foreground and clear background.

    A legitimate outline can match this heuristic; never treat it as proof or
    automatically rewrite the source. Return coordinates and local foreground RGB.
    """
    image = image.convert("RGBA")
    alpha = image.getchannel("A")
    box = alpha.getbbox()
    if box is None or not sum(alpha.histogram()[24:232]):
        return [], 0
    pixels = image.load()
    width, height = image.size
    suspects = []
    tested = 0
    opaque_near = alpha.point(lambda a: 255 if a >= 250 else 0).filter(ImageFilter.MaxFilter(9))
    clear_near = alpha.point(lambda a: 255 if a <= 8 else 0).filter(ImageFilter.MaxFilter(9))
    op, cl = opaque_near.load(), clear_near.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            r, g, b, a = pixels[x, y]
            if not 24 <= a <= 231:
                continue
            light = min(r, g, b) >= 225
            dark = max(r, g, b) <= 30
            if not (op[x,y] and cl[x,y]):
                continue
            # Require nearby transparency and an opaque interior, not merely
            # a dark or light semi-transparent patch in the middle of an asset.
            neighbors = []
            for radius in range(1,5):
                for ny in range(max(0,y-radius),min(height,y+radius+1)):
                    for nx in range(max(0,x-radius),min(width,x+radius+1)):
                        if max(abs(nx-x),abs(ny-y)) == radius and pixels[nx,ny][3] >= 250:
                            neighbors.append(pixels[nx,ny][:3])
                if neighbors:
                    break
            if not neighbors:
                continue
            tested += 1
            rgb = tuple(round(median(p[c] for p in neighbors)) for c in range(3))
            # Reject if even one adjacent opaque pixel already matches the edge:
            # this is often a valid anti-aliased outline.
            if any(max(abs(v - w) for v, w in zip((r, g, b), p)) <= 32 for p in neighbors):
                continue
            if light and sum((r, g, b)) / 3 - sum(rgb) / 3 >= 55:
                suspects.append((x, y, rgb, "light"))
            elif dark and sum(rgb) / 3 - sum((r, g, b)) / 3 >= 55:
                suspects.append((x, y, rgb, "dark"))
            elif max(abs(v-w) for v,w in zip((r,g,b),rgb)) >= 55:
                suspects.append((x, y, rgb, "colored"))
    return suspects, tested


def matte_report(image):
    suspects, tested = matte_candidates(image)
    return {"method": "contrasting-fringe-radius-4", "candidatePixels": tested,
            "lightPixels": sum(p[3] == "light" for p in suspects),
            "darkPixels": sum(p[3] == "dark" for p in suspects),
            "coloredPixels": sum(p[3] == "colored" for p in suspects),
            "review": len(suspects) >= 4}


def repair_matte(image):
    """Explicit, conservative correction; preserve alpha and all other pixels."""
    output = image.convert("RGBA")
    suspects, _ = matte_candidates(output)
    for x, y, rgb, kind in suspects:
        if kind == "colored":  # Intentional colored lighting is ambiguous.
            continue
        a = output.getpixel((x, y))[3]
        output.putpixel((x, y), (*rgb, a))
    return output, sum(p[3] != "colored" for p in suspects)


def _checker_cell(patch):
    size = patch.width
    colors = patch.getcolors(maxcolors=2)
    if not colors or len(colors) != 2:
        return None
    a, b = [p for _, p in colors]
    if any(p[3] != 255 or max(p[:3])-min(p[:3]) > 12 for p in (a,b)):
        return None
    if abs(sum(a[:3])-sum(b[:3])) < 24:
        return None
    p = patch.load()
    origin = p[0,0]

    def runs(values):
        result = []
        for value in values:
            if result and result[-1][0] == value:
                result[-1][1] += 1
            else:
                result.append([value,1])
        return result
    rx = runs([p[i,0] for i in range(size)])
    ry = runs([p[0,i] for i in range(size)])
    if min(len(rx),len(ry)) < 3:
        return None
    cell = rx[1][1]
    if cell < 2 or cell != ry[1][1] or rx[0][1] > cell or ry[0][1] > cell:
        return None
    if any(length != cell for _,length in rx[1:-1]+ry[1:-1]):
        return None
    phase_x,phase_y = cell-rx[0][1],cell-ry[0][1]
    other = b if origin == a else a
    if all(p[i,j] == (origin if ((i+phase_x)//cell+(j+phase_y)//cell)%2 == 0 else other)
           for j in range(size) for i in range(size)):
        return cell
    return None


def checkerboard_report(image):
    """Conservative detection of a regular opaque neutral checker at a corner.

    Also test a two-tone quantization of near-neutral opaque corners.
    """
    image = image.convert("RGBA")
    w,h = image.size
    matches = []
    for name,right,bottom in (("top-left",False,False),("top-right",True,False),
                              ("bottom-left",False,True),("bottom-right",True,True)):
        for size in sorted({min(n,w,h) for n in (16,32,64,96)},reverse=True):
            if size < 8:
                continue
            x,y = w-size if right else 0,h-size if bottom else 0
            patch=image.crop((x,y,x+size,y+size))
            cell = _checker_cell(patch)
            if cell is None and patch.getchannel("A").getextrema()==(255,255):
                rgb=patch.convert("RGB")
                if max(max(p)-min(p) for p in rgb.getdata())<=24:
                    gray=rgb.convert("L")
                    lo,hi=gray.getextrema()
                    if hi-lo>=24:
                        binary=gray.point(lambda v:255 if v>(lo+hi)/2 else 0).convert("RGBA")
                        cell=_checker_cell(binary)
            if cell is not None:
                matches.append({"corner":name,"cellPx":cell,"samplePx":size})
                break
    return {"review":bool(matches),"matchedCorners":matches,"method":"corner-checker-grid"}


def rgb_to_lab(rgb):
    def linear(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = map(linear, rgb)
    x = (0.4124564*r + 0.3575761*g + 0.1804375*b) / 0.95047
    y = 0.2126729*r + 0.7151522*g + 0.0721750*b
    z = (0.0193339*r + 0.1191920*g + 0.9503041*b) / 1.08883
    def f(t):
        return t**(1/3) if t > (6/29)**3 else t/(3*(6/29)**2)+4/29
    fx, fy, fz = map(f, (x, y, z))
    return 116*fy-16, 500*(fx-fy), 200*(fy-fz)


def delta_e00(first, second):
    """CIEDE2000 with unit parametric factors."""
    l1, a1, b1 = first
    l2, a2, b2 = second
    c1, c2 = math.hypot(a1,b1), math.hypot(a2,b2)
    c = (c1+c2)/2
    g = .5*(1-math.sqrt(c**7/(c**7+25**7)))
    a1, a2 = (1+g)*a1, (1+g)*a2
    c1, c2 = math.hypot(a1,b1), math.hypot(a2,b2)
    h1, h2 = math.degrees(math.atan2(b1,a1))%360, math.degrees(math.atan2(b2,a2))%360
    dh = h2-h1
    if c1*c2 == 0:
        dh = 0
    elif dh > 180:
        dh -= 360
    elif dh < -180:
        dh += 360
    dl, dc = l2-l1, c2-c1
    dH = 2*math.sqrt(c1*c2)*math.sin(math.radians(dh/2))
    lm, cm = (l1+l2)/2, (c1+c2)/2
    if c1*c2 == 0:
        hm = h1+h2
    elif abs(h1-h2) <= 180:
        hm = (h1+h2)/2
    else:
        hm = (h1+h2+360)/2 if h1+h2 < 360 else (h1+h2-360)/2
    cos = lambda h: math.cos(math.radians(h))
    t = 1-.17*cos(hm-30)+.24*cos(2*hm)+.32*cos(3*hm+6)-.20*cos(4*hm-63)
    sl = 1+.015*(lm-50)**2/math.sqrt(20+(lm-50)**2)
    sc, sh = 1+.045*cm, 1+.015*cm*t
    rt = -2*math.sqrt(cm**7/(cm**7+25**7))*math.sin(math.radians(60*math.exp(-((hm-275)/25)**2)))
    x,y,z = dl/sl,dc/sc,dH/sh
    return math.sqrt(max(0,x*x+y*y+z*z+rt*y*z))


def swatches(image, colors=16):
    """Sample opaque foreground only; bound memory for large canvases."""
    image = image.convert("RGBA")
    bbox = image.getchannel("A").point(lambda a: 255 if a >= 250 else 0).getbbox()
    if bbox is None:
        return []
    image = image.crop(bbox)
    step = max(1, math.ceil(math.sqrt(image.width*image.height/250000)))
    px = image.load()
    samples = [p[:3] for y in range(0,image.height,step) for x in range(0,image.width,step)
               if (p := px[x,y])[3] >= 250]
    if not samples:
        return []
    flat = Image.new("RGB",(len(samples),1))
    flat.putdata(samples)
    quantized = flat.quantize(colors=colors,method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette()
    return [{"rgb": palette[i*3:i*3+3], "coverage": count/len(samples)}
            for count,i in sorted(quantized.getcolors(),reverse=True)]


def palette_report(image, reference, tolerance=12.0, allowed_share=.10):
    candidate = swatches(image)
    if not candidate or not reference:
        return {"review": True, "reason":"no usable opaque palette samples"}
    labs = [rgb_to_lab(rgb) for rgb in reference]
    results = []
    for item in candidate:
        lab = rgb_to_lab(item["rgb"])
        distance = min(delta_e00(lab, ref) for ref in labs)
        results.append({**item,"deltaE00":round(distance,4),"outsideTolerance":distance > tolerance})
    share = sum(item["coverage"] for item in results if item["outsideTolerance"])
    candidate_labs = [rgb_to_lab(item["rgb"]) for item in candidate]
    missing = [rgb for rgb, lab in zip(reference, labs)
               if min(delta_e00(lab, c) for c in candidate_labs) > tolerance]
    return {"method":"bidirectional-swatch-CIEDE2000", "tolerance":tolerance,
            "allowedOutsideShare":allowed_share, "outsideShare":round(share,6),
            "candidateSwatches":results,"missingReferenceSwatches":missing,
            "review":share > allowed_share or bool(missing)}


def matched_report(image, reference, min_iou=.90, max_mae=.10):
    """Only for matched camera/pose/lighting/canvas; not semantic identity."""
    image, reference = image.convert("RGBA"), reference.convert("RGBA")
    if image.size != reference.size:
        return {"review": True, "reason":"matched-reference dimensions differ"}
    a,b = (im.getchannel("A").point(lambda v:255 if v >= 128 else 0) for im in (image,reference))
    intersection = ImageChops.multiply(a,b).histogram()[255]
    union = ImageChops.lighter(a,b).histogram()[255]
    if not union:
        return {"review": True, "reason":"matched silhouettes are empty"}
    iou = intersection/union
    # Black and white composites expose both RGB drift and alpha differences.
    # Restrict to union bounding box so empty canvas cannot dilute the score.
    bounds = ImageChops.lighter(image.getchannel("A"),reference.getchannel("A")).getbbox()
    errors = []
    for bg in ((0,0,0,255),(255,255,255,255)):
        comps = [Image.alpha_composite(Image.new("RGBA",im.size,bg),im).convert("RGB").crop(bounds)
                 for im in (image,reference)]
        errors.append(sum(ImageStat.Stat(ImageChops.difference(*comps)).mean)/(3*255))
    mae = max(errors)
    return {"method":"matched-silhouette-IoU-and-composite-MAE","silhouetteIoU":round(iou,6),
            "compositeMAE":round(mae,6),"minIoU":min_iou,"maxMAE":max_mae,
            "review":iou < min_iou or mae > max_mae}


def preview(image, target):
    """Four backgrounds, no source modification."""
    image = image.convert("RGBA")
    image.thumbnail((512,512))
    w,h = image.size
    canvas = Image.new("RGB",(2*w,2*(h+22)),(30,30,30))
    draw = ImageDraw.Draw(canvas)
    for i,(label,color) in enumerate((("Light","#f5f5f5"),("Dark","#202124"),
                                      ("Saturated","#db37a2"),("Checker","#dddddd"))):
        bg = Image.new("RGBA",(w,h),color)
        if i == 3:
            pattern = ImageDraw.Draw(bg)
            for y in range(0,h,12):
                for x in range(0,w,12):
                    if (x//12+y//12)%2:
                        pattern.rectangle((x,y,x+11,y+11),fill="#aaaaaa")
        x,y = (i%2)*w,(i//2)*(h+22)
        canvas.paste(Image.alpha_composite(bg,image).convert("RGB"),(x,y+22))
        draw.text((x+2,y+3),label,fill="white")
    canvas.save(target,format="PNG")
