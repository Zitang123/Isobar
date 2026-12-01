"""Render the Phase 1 vector plates and independently check the constructed fixture."""
import argparse
from itertools import combinations
from math import cos, isclose, sin
from pathlib import Path
from statistics import mean
from xml.etree import ElementTree as ET

from PySide6.QtCore import Qt, qVersion
from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


ROOT = Path(__file__).resolve().parent
NS = {'s': 'http://www.w3.org/2000/svg'}
PAGES = ('overview', 'forecast', 'scenarios', 'decision', 'benchmarks', 'evidence')
LABEL = 'ILLUSTRATIVE—NOT MODEL OUTPUT'


def fixture_check():
    # Closed form using E[d]=E[e]=0 and E[d e]=18 cos(0.6); no chart coordinates as inputs.
    moments = [(8, .35, 160, .8), (18, .9, 55, .5), (22, 1.1, 5, .55), (28, 1.4, -20, .65)]
    cross = 18 * cos(.6)
    candidates = []
    for k in range(101):
        h = k / 100
        revenues = [48 * (p*g + b*a*cross + h*((70-p)*20 - b*cross)) for g, a, p, b in moments]
        tail_loss = -min(revenues)
        candidates.append((mean(revenues) - .25*tail_loss, h, mean(revenues), tail_loss))
    _, hedge, revenue, loss = max(candidates)
    imbalance = (160 - .8*12*sin(.6)) * (8 - .35*1.5 - hedge*18.5)
    assert hedge == .51 and isclose(revenue, 31804.924318, abs_tol=1e-6)
    assert isclose(loss, -17284.724484, abs_tol=1e-6) and round(imbalance) == -303
    return hedge, revenue, loss, imbalance


def check_text_bounds(texts, width, height):
    boxes = []
    for element in texts:
        font = QFont(element.get('font-family'))
        font.setPixelSize(int(element.get('font-size')))
        font.setWeight(QFont.Weight(int(element.get('font-weight'))))
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(element.get('letter-spacing', 0)))
        metrics = QFontMetricsF(font)
        value = element.text or ''
        length = metrics.horizontalAdvance(value)
        x, y = float(element.get('x')), float(element.get('y'))
        left = x - {'middle': .5, 'end': 1., 'start': 0.}[element.get('text-anchor', 'start')] * length
        right = left + length
        assert left >= -.1 and right <= width+.1 and y-metrics.ascent() >= -.1 and y+metrics.descent() <= height+.1, value
        boxes.append((left, right, y, value))
    for first, second in combinations(boxes, 2):
        shared_width = min(first[1], second[1]) - max(first[0], second[0])
        assert abs(first[2]-second[2]) >= 4 or shared_width <= 1.2, (first[3], second[3])


def check_plate(src, output):
    root = ET.parse(src).getroot()
    texts = root.findall('.//s:text', NS)
    values = [str(element.text) for element in texts]
    assert LABEL in values and root.find('s:desc', NS) is not None and root.find('s:title', NS) is not None
    assert root.find('.//s:script', NS) is None and root.find('.//s:image', NS) is None
    if 'benchmarks' in src.name:
        assert values.count('Unscored') == 4
    if 'decision-' in src.name:
        assert {'51%', '£31,805', '−£17,285'} <= set(values)
    if 'scenarios-' in src.name:
        assert {'−£303', '−50'} <= set(values)
    renderer = QSvgRenderer(str(src))
    size = renderer.defaultSize()
    assert renderer.isValid() and size.width() == int(root.get('width')) and size.height() == int(root.get('height'))
    check_text_bounds(texts, size.width(), size.height())
    raster = QImage(size, QImage.Format.Format_ARGB32)
    raster.fill(Qt.GlobalColor.transparent)
    painter = QPainter(raster)
    renderer.render(painter)
    painter.end()
    assert raster.save(str(output/(src.stem+'.png')))
    # Sample the pixels of the actual render to reject blank or transparent images.
    colors = {raster.pixelColor(x, y).rgb() for x in range(0, size.width(), 4) for y in range(0, size.height(), 4)}
    assert len(colors) > 100, src.name
    return len(values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='Scratch directory for PNG review images')
    output = parser.parse_args().out
    output.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    required_fonts = {'STIX Two Text', 'Helvetica Neue', 'Menlo'}
    print('Qt', qVersion(), 'unavailable typefaces', sorted(required_fonts - set(QFontDatabase.families())))
    expected = {'a-terminal', 'b-exceptions'} | {f'b-{page}-{size}' for page in PAGES for size in ('desktop', 'narrow')}
    files = sorted(ROOT.glob('*.svg'))
    assert {p.stem for p in files} == expected
    count = sum(check_plate(p, output) for p in files)
    hedge, revenue, loss, imbalance = fixture_check()
    print(f'{len(files)} exports rendered, {count} text elements pass canvas and same-baseline checks.')
    print(f'Closed-form fixture: h={hedge:.2f}, E[R]={revenue:.6f}, CVaR={loss:.6f}, SP25 imbalance cashflow={imbalance:.6f}.')
    app.quit()


if __name__ == '__main__':
    main()
