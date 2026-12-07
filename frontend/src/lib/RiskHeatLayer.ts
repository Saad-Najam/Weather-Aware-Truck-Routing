import L from "leaflet";
import { blendRiskColor } from "./risk";

export interface HeatSample {
  lat: number;
  lng: number;
  level: number; // 0 Low .. 4 No Travel
}

const CELL_PX = 8; // resolution of the intermediate grid; upscaled with smoothing
const PAD_FRACTION = 0.25; // canvas extends past the viewport so panning never shows blank edges
const RADIUS_MILES = 30;
const MIN_RADIUS_PX = 14;
const MAX_RADIUS_PX = 170;

/**
 * Canvas heat layer that shows *risk level*, not point density.
 *
 * Why not leaflet.heat? It sums intensities, so five overlapping Low-risk points
 * would render as High. Here each pixel is a Gaussian-weighted *average* of nearby
 * levels (weighted slightly towards riskier samples so a severe cell is not washed
 * out by calm neighbours), and opacity comes from how close the samples are. The
 * colours therefore agree with the checkpoint markers.
 *
 * Redraw cost is O(samples x kernel cells) on a low-res grid (~100k ops), so
 * scrubbing the forecast slider stays smooth.
 */
export class RiskHeatLayer {
  private canvas = document.createElement("canvas");
  private grid = document.createElement("canvas");
  private samples: HeatSample[] = [];
  private frame = 0;
  private onMove = () => this.schedule();
  private onZoomAnim = (e: L.ZoomAnimEvent) => this.animateZoom(e);

  constructor(private map: L.Map) {
    const pane = map.getPane("heat") ?? map.createPane("heat");
    pane.style.zIndex = "350"; // under routes/markers (overlay pane = 400)
    pane.style.pointerEvents = "none";
    this.canvas.className = "risk-heat-canvas leaflet-zoom-animated";
    pane.appendChild(this.canvas);
    map.on("move zoomend resize", this.onMove);
    if (map.options.zoomAnimation && L.Browser.any3d) map.on("zoomanim", this.onZoomAnim);
    this.schedule();
  }

  setSamples(samples: HeatSample[]): void {
    this.samples = samples;
    this.schedule();
  }

  remove(): void {
    cancelAnimationFrame(this.frame);
    this.map.off("move zoomend resize", this.onMove);
    this.map.off("zoomanim", this.onZoomAnim);
    this.canvas.remove();
  }

  private schedule(): void {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      this.draw();
    });
  }

  private radiusPx(): number {
    const center = this.map.getCenter();
    const metersPerPx = (40075016.686 * Math.cos((center.lat * Math.PI) / 180)) / (256 * 2 ** this.map.getZoom());
    return Math.max(MIN_RADIUS_PX, Math.min(MAX_RADIUS_PX, (RADIUS_MILES * 1609.344) / metersPerPx));
  }

  private animateZoom(e: L.ZoomAnimEvent): void {
    const scale = this.map.getZoomScale(e.zoom, this.map.getZoom());
    const nw = this.map.layerPointToLatLng(L.DomUtil.getPosition(this.canvas));
    // _latLngToNewLayerPoint is Leaflet's own (private) helper for zoom animations.
    const offset = (this.map as unknown as { _latLngToNewLayerPoint(l: L.LatLng, z: number, c: L.LatLng): L.Point })
      ._latLngToNewLayerPoint(nw, e.zoom, e.center);
    L.DomUtil.setTransform(this.canvas, offset, scale);
  }

  private draw(): void {
    const size = this.map.getSize();
    const pad = Math.round(Math.max(size.x, size.y) * PAD_FRACTION);
    const W = size.x + 2 * pad;
    const H = size.y + 2 * pad;
    if (this.canvas.width !== W || this.canvas.height !== H) {
      this.canvas.width = W;
      this.canvas.height = H;
    }
    L.DomUtil.setPosition(this.canvas, this.map.containerPointToLayerPoint([-pad, -pad]));

    const ctx = this.canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, W, H);
    if (!this.samples.length) return;

    const gw = Math.ceil(W / CELL_PX);
    const gh = Math.ceil(H / CELL_PX);
    const coverage = new Float32Array(gw * gh);
    const weight = new Float32Array(gw * gh);
    const weighted = new Float32Array(gw * gh);

    const sigma = this.radiusPx() / 2;
    const reach = sigma * 2.4;
    const twoSigma2 = 2 * sigma * sigma;

    for (const s of this.samples) {
      const p = this.map.latLngToContainerPoint([s.lat, s.lng]);
      const x = p.x + pad;
      const y = p.y + pad;
      if (x < -reach || y < -reach || x > W + reach || y > H + reach) continue;
      const bias = 1 + s.level; // riskier samples count more in the average
      const gx0 = Math.max(0, Math.floor((x - reach) / CELL_PX));
      const gx1 = Math.min(gw - 1, Math.ceil((x + reach) / CELL_PX));
      const gy0 = Math.max(0, Math.floor((y - reach) / CELL_PX));
      const gy1 = Math.min(gh - 1, Math.ceil((y + reach) / CELL_PX));
      for (let gy = gy0; gy <= gy1; gy++) {
        const dy = (gy + 0.5) * CELL_PX - y;
        for (let gx = gx0; gx <= gx1; gx++) {
          const dx = (gx + 0.5) * CELL_PX - x;
          const g = Math.exp(-(dx * dx + dy * dy) / twoSigma2);
          const i = gy * gw + gx;
          coverage[i] += g;
          weight[i] += g * bias;
          weighted[i] += g * bias * s.level;
        }
      }
    }

    const image = new ImageData(gw, gh);
    for (let i = 0; i < coverage.length; i++) {
      if (coverage[i] < 0.03) continue;
      const [r, g, b] = blendRiskColor(weighted[i] / weight[i]);
      const o = i * 4;
      image.data[o] = r;
      image.data[o + 1] = g;
      image.data[o + 2] = b;
      image.data[o + 3] = Math.round(255 * 0.6 * (1 - Math.exp(-2.2 * coverage[i])));
    }
    this.grid.width = gw;
    this.grid.height = gh;
    this.grid.getContext("2d")?.putImageData(image, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(this.grid, 0, 0, gw * CELL_PX, gh * CELL_PX);
  }
}
