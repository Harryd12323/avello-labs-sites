/* metal.js -- the ring's gold: what it reflects, its colour, and how its highlights are finished.

   Metal shows only what it mirrors. Jewellery is photographed in a dark room between large soft light boxes: the boxes give
   broad clean highlights and the dark gaps between them give the contrast that makes metal read as metal. So the gold here
   reflects a small studio built in code (no download): soft-edged light boxes round a dark room over a pale table, plus a
   few small hard lamps for pin-sharp sparkle. Only the gold reflects it; the stone keeps the photographed studio.

   Its highlights are finished with the Khronos PBR Neutral curve, made for product pictures, inside the gold's own shader:
   colour stays true up to a bright highlight (a film-like curve bleaches lit gold to cream), and the rest of the picture keeps
   the renderer's own curve. Same approach as our earlier jewellery builders; written for this ring. */
import * as THREE from "three";

// Jewellery yellow gold, linear RGB at normal incidence: an alloy, paler and less green than pure gold.
export const GOLD = [0.945, 0.69, 0.33];

function softTexture(kind) {       // "box": a soft-edged light box; "lamp": a round hard lamp; "glow": light spilling round a box
  const n = 128, data = new Uint8Array(n * n * 4);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const u = (x + 0.5) / n * 2 - 1, v = (y + 0.5) / n * 2 - 1;
    let val;
    if (kind === "glow") val = Math.max(0, 1 - Math.hypot(u, v)) ** 2;
    else {
      let edge;
      if (kind === "lamp") edge = 1 - Math.hypot(u, v);
      else { const r = 0.16, qx = Math.max(Math.abs(u) - (1 - r), 0), qy = Math.max(Math.abs(v) - (1 - r), 0); edge = Math.min(1 - Math.abs(u), 1 - Math.abs(v), r - Math.hypot(qx, qy)); }
      const t = Math.min(Math.max(edge / 0.09, 0), 1), soft = t * t * (3 - 2 * t);
      val = soft * (kind === "lamp" ? 1 : 0.62 + 0.38 * (1 - Math.min(1, (u * u + v * v) / 1.6)));     // a box is a touch brighter in the middle
    }
    const k = (y * n + x) * 4; data[k] = data[k + 1] = data[k + 2] = Math.round(255 * val); data[k + 3] = 255;
  }
  const t = new THREE.DataTexture(data, n, n, THREE.RGBAFormat); t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true;
  return t;
}

// Light boxes: [turn round the ring in degrees (0 = toward the camera, + = right), height in degrees, width, height, brightness]
const BOXES = [[0, 78, 13, 9, 1.55], [-58, 22, 4.6, 12, 1.9], [62, 14, 3.0, 11, 1.35], [148, 30, 8, 5, 1.6], [-135, 12, 4, 9, 1.1], [8, -4, 10, 3.6, 0.7]];
// Small hard lamps: [turn, height, size, brightness]
const LAMPS = [[-28, 48, 0.34, 20], [34, 58, 0.3, 18], [100, 40, 0.3, 16], [-100, 36, 0.3, 14], [175, 55, 0.32, 16], [20, 24, 0.22, 12]];

/* The studio as a filtered reflection map (a PMREM texture), ready for material.envMap. */
export function makeStudio(renderer) {
  const scene = new THREE.Scene(), junk = [];
  const room = new THREE.SphereGeometry(30, 48, 32), pos = room.attributes.position, col = new Float32Array(pos.count * 3);
  for (let i = 0; i < pos.count; i++) {      // dark walls and ceiling, a pale table below; the faintest cool cast in the shadows
    const h = pos.getY(i) / 30;
    const v = h < 0 ? 0.3 + 0.34 * Math.min(1, -h * 3) - 0.2 * Math.max(0, -h - 0.45) : 0.3 * Math.max(0, 1 - h * 5) + 0.1 + 0.04 * h;
    col[i * 3] = v * 0.98; col[i * 3 + 1] = v * 0.99; col[i * 3 + 2] = v * 1.03;
  }
  room.setAttribute("color", new THREE.BufferAttribute(col, 3));
  const roomMat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, depthWrite: false });
  scene.add(new THREE.Mesh(room, roomMat)); junk.push(room, roomMat);
  const box = softTexture("box"), lamp = softTexture("lamp"), glow = softTexture("glow"), plane = new THREE.PlaneGeometry(1, 1); junk.push(box, lamp, glow, plane);
  const put = (turn, up, w, h, k, tex, tint) => {
    const a = THREE.MathUtils.degToRad(turn), e = THREE.MathUtils.degToRad(up), R = 10;
    const mat = new THREE.MeshBasicMaterial({ map: tex, color: new THREE.Color(k * tint[0], k * tint[1], k * tint[2]), blending: THREE.AdditiveBlending, depthTest: false, depthWrite: false, side: THREE.DoubleSide, transparent: true });
    const m = new THREE.Mesh(plane, mat); m.scale.set(w, h, 1);
    m.position.set(R * Math.cos(e) * Math.sin(a), R * Math.sin(e), R * Math.cos(e) * Math.cos(a)); m.lookAt(0, 0, 0);
    scene.add(m); junk.push(mat);
  };
  for (const [turn, up, w, h, k] of BOXES) put(turn, up, w * 2.6, h * 2.6, k * 0.16, glow, [1, 1, 1]);      // so the dark between boxes is never one flat tone
  BOXES.forEach(([turn, up, w, h, k], i) => put(turn, up, w, h, k, box, i === 1 ? [1, 0.985, 0.96] : i === 3 ? [0.97, 0.985, 1] : [1, 1, 1]));   // key a hair warm, rim a hair cool
  for (const [turn, up, d, k] of LAMPS) put(turn, up, d, d, k, lamp, [1, 1, 1]);
  const gen = new THREE.PMREMGenerator(renderer), target = gen.fromScene(scene, 0, 0.1, 100);
  gen.dispose(); junk.forEach((j) => j.dispose());
  return target.texture;
}

const TONE = `
vec3 ringMetalTone( vec3 color ) {
  const float startCompression = 0.8 - 0.04, desaturation = 0.15;
  float x = min( color.r, min( color.g, color.b ) );
  float offset = x < 0.08 ? x - 6.25 * x * x : 0.04;
  color -= offset;
  float peak = max( color.r, max( color.g, color.b ) );
  if ( peak < startCompression ) return color;
  float d = 1.0 - startCompression;
  float newPeak = 1.0 - d * d / ( peak + d - startCompression );
  color *= newPeak / peak;
  float g = 1.0 - 1.0 / ( desaturation * ( peak - newPeak ) + 1.0 );
  return mix( color, vec3( newPeak ), g );
}`;

/* Polished gold that reflects the studio and finishes its own highlights. */
export function goldMaterial(studio, exposure = 1) {
  const m = new THREE.MeshPhysicalMaterial({ metalness: 1, roughness: 0.035, envMap: studio, envMapIntensity: 1 });
  m.color.setRGB(GOLD[0], GOLD[1], GOLD[2]);
  m.toneMapped = false;
  const ex = { value: exposure };
  m.onBeforeCompile = (sh) => {
    sh.uniforms.ringExposure = ex;
    sh.fragmentShader = sh.fragmentShader
      .replace("void main() {", "uniform float ringExposure;" + TONE + "\nvoid main() {")
      .replace("#include <tonemapping_fragment>", "gl_FragColor.rgb = ringMetalTone( gl_FragColor.rgb * ringExposure );");
  };
  m.customProgramCacheKey = () => "ring-gold-tone";
  return m;
}
