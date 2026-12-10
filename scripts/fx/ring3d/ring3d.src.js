/* ring3d: the product flip ring drawn live with Three.js, in place of the rendered frames.
   Bundled into assets/fx/ring3d/ring3d.js by scripts/fx/ring3d/build.sh (three and three-mesh-bvh are MIT).

   frames.js still runs the section: scroll, drag, easing, captions and the background colour. When a section has
   data-live, frames.js asks FX.ring3d(pin, opts) for a live view and, if it starts, calls view.draw(turn, stone) on every
   eased step instead of drawing a frame: turn is 0..1 of a full turn, stone is 0 (sapphire) to 1 (ruby). The 120 rendered
   frames stay as the fallback: no WebGL 2, a weak or slow device, or reduced motion (frames.js never asks then).

   How it is lit and shaded (the same approach as the jewellery builders we have made before, with our own ring):
   - Gold: reflects a small photo studio built in code (soft light boxes and hard lamps in a dark room, see metal.js), with
     jewellery gold's colour, mirror polished, and its highlights finished with a colour-true product curve.
   - Stone: each pixel's view ray is bent into the stone, bounced off the inside of its real facets until it escapes, then
     looks up a photographed studio (Poly Haven "Studio Small 08", CC0); red, green and blue bend slightly differently
     (fire), the colour soaks in with distance, small bright lamps give the pin-point sparkle, and a white card on the
     viewer's side with a darker ring round the lens gives the pattern of bright facets and dark arrows. Light that would
     leave a coloured stone downwards comes back off the gold under it instead.
   - Shadow: a broad soft one, and a tight one right where the band meets the floor so it sits on it.
   - Floor reflection: the ring mirrored in the floor, fading and blurring with height (floor.js).
   - Speed: the picture drops resolution while it moves on a slow device, and gives up for the frames if it stays slow. */
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { HDRLoader } from "three/examples/jsm/loaders/HDRLoader.js";
import { HorizontalBlurShader } from "three/examples/jsm/shaders/HorizontalBlurShader.js";
import { VerticalBlurShader } from "three/examples/jsm/shaders/VerticalBlurShader.js";
import { makeStudio, goldMaterial } from "./metal.js";
import { makeFloorMirror } from "./floor.js";
import { MeshBVH, MeshBVHUniformStruct, shaderStructs, shaderIntersectFunction } from "three-mesh-bvh";

const STONES = {                                             // refractive index, red-blue spread, colour left after crossing once
  sapphire: { ior: 1.77, spread: 0.005, through: [0.02, 0.09, 0.62] },
  ruby:     { ior: 1.77, spread: 0.005, through: [0.72, 0.015, 0.06] },
};

/* Can this device draw it well? WebGL 2, and not a phone that says it is short of memory or cores, or asked to save data. */
function capable() {
  const n = navigator, c = n.connection;
  if (c && c.saveData) return false;
  if ((n.deviceMemory && n.deviceMemory < 4) || (n.hardwareConcurrency && n.hardwareConcurrency < 4)) return false;
  try { return !!document.createElement("canvas").getContext("webgl2"); } catch (e) { return false; }
}

const SPARKS = [...Array(14)].map((_, i) => {
  const y = 0.12 + 0.86 * ((i + 0.5) / 14), a = i * 2.39996, r = Math.sqrt(1 - y * y);
  return new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a));
});

function stoneMaterial(env, bvh) {
  const s = STONES.sapphire;
  return new THREE.ShaderMaterial({
    uniforms: {
      envMap: { value: env }, envIntensity: { value: 1.7 }, fill: { value: 0.2 }, frontFill: { value: 0.26 }, sparkPower: { value: 14 }, sparks: { value: SPARKS },
      eyeShade: { value: 0.4 }, surround: { value: 0.8 }, gemContrast: { value: 1.15 }, foil: { value: 1 }, seat: { value: new THREE.Vector3(1, 1, 1) }, seatGain: { value: 0.85 },
      bvh: { value: bvh }, ior: { value: s.ior }, spread: { value: s.spread }, absorb: { value: new THREE.Vector3() },
      unit: { value: 1 }, bounces: { value: 6 }, fire: { value: 1 },
    },
    vertexShader: /* glsl */`
      varying vec3 vWorld; varying vec3 vWorldNormal; varying vec3 vLocal; varying vec3 vLocalNormal;
      void main() {
        vLocal = position; vLocalNormal = normal;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorld = wp.xyz; vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }`,
    fragmentShader: /* glsl */`
      #include <common>
      precision highp isampler2D; precision highp usampler2D;
      ${shaderStructs}
      ${shaderIntersectFunction}
      varying vec3 vWorld; varying vec3 vWorldNormal; varying vec3 vLocal; varying vec3 vLocalNormal;
      uniform sampler2D envMap; uniform float envIntensity; uniform float fill; uniform float frontFill; uniform float sparkPower; uniform vec3 sparks[14];
      uniform float surround; uniform float gemContrast; uniform float foil; uniform float eyeShade; uniform vec3 seat; uniform float seatGain; uniform BVH bvh; uniform float ior; uniform float spread;
      uniform vec3 absorb; uniform float unit; uniform int bounces; uniform float fire;
      uniform mat4 modelMatrix;

      // What the stone sees in a direction: the studio photo, a soft light tent above, small hard lamps, a white card on the
      // viewer's side, a dark patch where the viewer's own head is and a wider ring of shade round the lens. The stone shows
      // those as bright facets with dark arrows and wedges between them, which is what lets a cut read.
      vec3 lightFrom(vec3 dir, vec3 toEye) {
        dir = normalize(dir);
        vec3 c = texture2D(envMap, equirectUv(dir)).rgb * envIntensity + fill * (0.3 + 0.7 * max(dir.y, 0.0));
        float s = 0.0;
        for (int i = 0; i < 14; i++) s += smoothstep(0.9974, 0.9991, dot(dir, sparks[i]));
        c += s * sparkPower;
        float te = dot(dir, toEye);
        c += frontFill * smoothstep(0.25, 0.8, te);
        return c * mix(1.0, eyeShade, smoothstep(0.9, 0.985, te)) * mix(1.0, surround, smoothstep(0.5, 0.82, te));
      }
      // Follow the ray inside the stone (its own space) until it escapes; report how far it went and whether it left downwards.
      vec3 through(vec3 dir, vec3 n, float k, mat4 toLocal, out float travelled, out float down) {
        vec3 rd = normalize((toLocal * vec4(refract(dir, n, 1.0 / k), 0.0)).xyz);
        vec3 ro = vLocal + rd * 0.0005 * unit;
        travelled = 0.0; down = 0.0;
        for (int i = 0; i < 8; i++) {
          if (i >= bounces) break;
          uvec4 fi = uvec4(0u); vec3 fn = vec3(0.0, 0.0, 1.0); vec3 bary = vec3(0.0); float side = 1.0; float dist = 0.0;
          if (!bvhIntersectFirstHit(bvh, ro, rd, fi, fn, bary, side, dist)) break;
          travelled += dist / unit;                 // in stone widths, so the colour doesn't depend on the model's units
          vec3 hit = ro + rd * dist;
          vec3 out_ = refract(rd, fn, k);
          // Leaving a coloured stone downwards it would show the setting as one flat patch: there the light comes back off
          // the gold and carries on inside, so the facets break it up.
          vec3 outW = (modelMatrix * vec4(out_, 0.0)).xyz;
          if (dot(out_, out_) > 0.0 && !(foil > 0.5 && outW.y < 0.0 && i < bounces - 1)) { rd = out_; break; }
          if (dot(out_, out_) > 0.0) down = 1.0;
          rd = reflect(rd, fn);
          ro = hit + rd * 0.0005 * unit;
        }
        vec3 w = normalize((modelMatrix * vec4(rd, 0.0)).xyz);
        if (w.y < 0.0) { w.y = -w.y; down = 1.0; }          // light heading into the setting comes back off the gold under it
        return w;
      }
      void main() {
        mat4 toLocal = inverse(modelMatrix);
        vec3 n = normalize(vWorldNormal);
        vec3 v = normalize(vWorld - cameraPosition), toEye = -v;
        if (dot(n, v) > 0.0) n = -n;
        float f0 = pow((ior - 1.0) / (ior + 1.0), 2.0);
        float fresnel = f0 + (1.0 - f0) * pow(1.0 - clamp(dot(-v, n), 0.0, 1.0), 5.0);
        float tg, dg_; vec3 dg = through(v, n, ior, toLocal, tg, dg_);
        vec3 dr = dg, db = dg; float tr = tg, tb = tg, o2;
        if (fire > 0.5) {
          dr = through(v, n, ior * (1.0 - spread), toLocal, tr, o2);
          db = through(v, n, ior * (1.0 + spread), toLocal, tb, o2);
        }
        vec3 inner = vec3(lightFrom(dr, toEye).r * exp(-absorb.r * tr), lightFrom(dg, toEye).g * exp(-absorb.g * tg), lightFrom(db, toEye).b * exp(-absorb.b * tb));
        inner *= mix(vec3(1.0), seat * seatGain, dg_);
        inner = pow(max(inner, vec3(0.0)), vec3(gemContrast));          // mid-tones down, highlights kept: the pattern reads
        vec3 col = mix(inner, lightFrom(reflect(v, n), toEye), fresnel);
        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}

/* The model is stored compactly (16-bit numbers); the stone's light tracing needs ordinary floating point positions. */
function plain(geo) {
  const out = new THREE.BufferGeometry();
  for (const name of ["position", "normal"]) {
    const a = geo.getAttribute(name); if (!a) continue;
    const f = new Float32Array(a.count * 3);
    for (let i = 0; i < a.count; i++) { f[i * 3] = a.getX(i); f[i * 3 + 1] = a.getY(i); f[i * 3 + 2] = a.getZ(i); }
    out.setAttribute(name, new THREE.BufferAttribute(f, 3));
  }
  return out;
}

const loaded = {};        // the model and the studio are fetched once per page, however many rings it shows
function fetchAssets(base) {
  if (!loaded[base]) loaded[base] = Promise.all([new HDRLoader().loadAsync(base + "studio.hdr"), new GLTFLoader().loadAsync(base + "ring.glb")]);
  return loaded[base];
}

function start(pin, opts) {
  opts = opts || {};
  if (!opts.force && !capable()) return Promise.reject(new Error("device not suited"));
  const base = opts.base || "/assets/fx/ring3d/";
  const canvas = document.createElement("canvas");
  canvas.className = "fx-frames-canvas fx-ring3d-canvas";
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, premultipliedAlpha: true, powerPreference: "high-performance" }); }
  catch (e) { return Promise.reject(e); }
  const BASE_RATIO = Math.min(window.devicePixelRatio || 1, 2);
  renderer.setPixelRatio(BASE_RATIO);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;   // the gold uses its own colour-true curve (metal.js)
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setClearColor(0x000000, 0);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(16.4, 1, 0.5, 40);       // the rendered frames' camera: 125 mm lens, 5.2 back, 1.2 up
  camera.position.set(0, 1.2, 5.2); camera.lookAt(0, 0.52, 0);
  const spin = new THREE.Group();
  scene.add(spin);

  return fetchAssets(base).then(([hdr, gltf]) => {
    const env = hdr; env.mapping = THREE.UVMapping; env.needsUpdate = true;       // the stone looks the photo up itself
    const studio = makeStudio(renderer);                                          // what the gold mirrors

    const stoneMats = [];
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      if (/stone/i.test(o.material.name) || /stone/i.test(o.name)) {
        const g = plain(o.geometry.toNonIndexed()); g.computeVertexNormals();        // flat facets, in plain numbers for the search tree
        o.geometry = g;
        const tree = new MeshBVHUniformStruct(); tree.updateFrom(new MeshBVH(g, { maxLeafSize: 1 }));
        o.userData.tree = tree;
        g.computeBoundingBox(); const sz = new THREE.Vector3(); g.boundingBox.getSize(sz); o.userData.unit = Math.max(sz.x, sz.z);
        o.material = stoneMaterial(env, tree); o.material.uniforms.unit.value = o.userData.unit; stoneMats.push(o.material);
      } else {
        o.material = goldMaterial(studio, renderer.toneMappingExposure);
      }
    });
    // Place the model exactly. Its stored bounds include a few stray points, so the size is set from those (that is how the
    // rendered frames sized it: same scale, same look), but the placement uses the real points: centred on the turning
    // axis so it doesn't wobble, and just above the floor so the shadow and the reflection meet the band.
    const box = new THREE.Box3().setFromObject(gltf.scene), size = box.getSize(new THREE.Vector3());
    gltf.scene.scale.multiplyScalar(1 / size.y);
    box.setFromObject(gltf.scene, true);
    const mid = box.getCenter(new THREE.Vector3());
    gltf.scene.position.x -= mid.x; gltf.scene.position.z -= mid.z; gltf.scene.position.y += 0.012 - box.min.y;
    const drop = box.min.y - 0.012;                 // it now sits lower than in the frames: lower the camera with it, so it
    camera.position.y -= drop;                      // appears in exactly the same place on screen as the rendered frames
    camera.lookAt(0, 0.52 - drop, 0);
    spin.add(gltf.scene);
    /* ---- Shadows: a broad soft one, and a tight one where the band meets the floor ----
       A camera under the ring records how near each part is to the floor (broad nearness in alpha, tight in red, in one
       look); each is copied to its own picture, blurred, and laid on the floor. Sizes are in ring heights. */
    const SH = { size: 2.1, reach: 0.33, tight: 0.055, res: 512, darkness: 0.62, contact: 0.5, contactBlur: 0.55 };
    const rt = () => { const t = new THREE.WebGLRenderTarget(SH.res, SH.res); t.texture.generateMipmaps = false; return t; };
    const rtN = rt(), rtA = rt(), rtB = rt(), rtC = rt();
    const groundGeo = new THREE.PlaneGeometry(SH.size, SH.size).rotateX(Math.PI / 2);
    const shadowPlane = new THREE.Mesh(groundGeo, new THREE.MeshBasicMaterial({ map: rtA.texture, transparent: true, depthWrite: false, toneMapped: false }));
    shadowPlane.scale.y = -1; shadowPlane.position.y = 0.001;
    const contactPlane = new THREE.Mesh(groundGeo, new THREE.MeshBasicMaterial({ map: rtC.texture, transparent: true, depthWrite: false, toneMapped: false }));
    contactPlane.scale.y = -1; contactPlane.position.y = 0.002; contactPlane.renderOrder = 1;
    const blurPlane = new THREE.Mesh(groundGeo); blurPlane.visible = false;
    const shadowCam = new THREE.OrthographicCamera(-SH.size / 2, SH.size / 2, SH.size / 2, -SH.size / 2, 0, SH.reach);
    shadowCam.rotation.x = Math.PI / 2;
    scene.add(shadowPlane, contactPlane, blurPlane, shadowCam);
    const nearness = new THREE.ShaderMaterial({
      uniforms: { reach: { value: SH.reach }, tight: { value: SH.tight } },
      vertexShader: "varying float vUp; void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); vUp = -mv.z; gl_Position = projectionMatrix * mv; }",
      fragmentShader: "uniform float reach; uniform float tight; varying float vUp; void main() { float k = clamp(1.0 - vUp / reach, 0.0, 1.0), kt = clamp(1.0 - vUp / tight, 0.0, 1.0); gl_FragColor = vec4(kt * kt, 0.0, 0.0, k * k); }",
      side: THREE.DoubleSide, blending: THREE.NoBlending,
    });
    const pick = new THREE.ShaderMaterial({
      uniforms: { tDiffuse: { value: rtN.texture }, pick: { value: new THREE.Vector4() }, darkness: { value: 1 } },
      vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: "uniform sampler2D tDiffuse; uniform vec4 pick; uniform float darkness; varying vec2 vUv; void main() { vec4 t = texture2D(tDiffuse, vUv); t.r = min(t.r, t.a); gl_FragColor = vec4(0.02, 0.024, 0.045, dot(t, pick) * darkness); }",
      depthTest: false, blending: THREE.NoBlending,
    });
    function pickOut(target, r, a, darkness) {
      blurPlane.visible = true; blurPlane.material = pick; pick.uniforms.pick.value.set(r, 0, 0, a); pick.uniforms.darkness.value = darkness;
      renderer.setRenderTarget(target); renderer.render(blurPlane, shadowCam); blurPlane.visible = false;
    }
    const hB = new THREE.ShaderMaterial(HorizontalBlurShader), vB = new THREE.ShaderMaterial(VerticalBlurShader);
    hB.depthTest = vB.depthTest = false;
    function blur(amount, target = rtA) {
      blurPlane.visible = true;
      blurPlane.material = hB; hB.uniforms.tDiffuse.value = target.texture; hB.uniforms.h.value = amount / 256;
      renderer.setRenderTarget(rtB); renderer.render(blurPlane, shadowCam);
      blurPlane.material = vB; vB.uniforms.tDiffuse.value = rtB.texture; vB.uniforms.v.value = amount / 256;
      renderer.setRenderTarget(target); renderer.render(blurPlane, shadowCam);
      blurPlane.visible = false;
    }
    const mirror = makeFloorMirror(renderer, scene, { hide: [shadowPlane, contactPlane], fade: 0.26, scale: 0.85, maxPx: 1100 });
    mirror.place(0, SH.size);
    function shadow() {
      shadowPlane.visible = contactPlane.visible = false; scene.overrideMaterial = nearness;
      renderer.setRenderTarget(rtN); renderer.clear(); renderer.render(scene, shadowCam);
      scene.overrideMaterial = null;
      pickOut(rtA, 0, 1, SH.darkness); pickOut(rtC, 1, 0, SH.contact);
      blur(3.2); blur(1.2); blur(SH.contactBlur, rtC);
      renderer.setRenderTarget(null); shadowPlane.visible = contactPlane.visible = true;
    }

    /* ---- Where the ring sits on screen: the same square the rendered frames are drawn in ---- */
    let W = 0, H = 0;
    function resize() {
      const w = pin.clientWidth, h = pin.clientHeight;
      if (!w || !h) return;
      W = w; H = h;
      renderer.setSize(w, h, false);
      const wide = w > h, z = wide ? +(opts.zoom || 1) : 1;
      const S = Math.min(w, h) * z, top = wide ? (1 - z) * 0.85 * h : (h - S) / 2;
      camera.aspect = w / h;
      camera.fov = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(16.4 / 2)) * h / S) * 180 / Math.PI;
      camera.updateProjectionMatrix();
      const cy = top + S / 2, ndcY = 1 - 2 * cy / h;                 // move the picture's middle to the square's middle
      camera.projectionMatrix.elements[9] = -ndcY; camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
      paint();
    }

    /* ---- Drawing, with lower quality while moving on a slow device ---- */
    let turn = 0, stone = 0, lastStone = -1, level = 0, lastT = 0, pace = 16, slow = 0, settleTimer = 0, gaveUp = false;
    const LEVELS = [{ scale: 1, bounces: 6, fire: 1 }, { scale: 0.8, bounces: 5, fire: 0 }, { scale: 0.62, bounces: 4, fire: 0 }];
    function setLevel(i) {
      level = i; const L = LEVELS[i];
      renderer.setPixelRatio(Math.max(0.6, BASE_RATIO * L.scale)); renderer.setSize(W, H, false); mirror.light = i > 0;
      stoneMats.forEach((m) => { m.uniforms.bounces.value = L.bounces; m.uniforms.fire.value = L.fire; });
    }
    function setStone(t) {
      if (Math.abs(t - lastStone) < 0.002) return;
      lastStone = t;
      const a = STONES.sapphire.through, b = STONES.ruby.through;
      const absorb = a.map((c, i) => -Math.log(c + (b[i] - c) * t));
      stoneMats.forEach((m) => m.uniforms.absorb.value.set(absorb[0], absorb[1], absorb[2]));
    }
    function paint() {
      if (!W) return;
      spin.rotation.y = turn * Math.PI * 2;
      setStone(stone);
      shadow();
      mirror.draw(camera);
    }
    const view = {
      canvas,
      draw(t, s, moving) {
        turn = t; stone = s;
        const now = performance.now();
        if (moving && lastT && now - lastT < 200) {
          pace = pace * 0.7 + (now - lastT) * 0.3;
          if (pace > 30) { if (++slow > 4) { slow = 0; pace = 18; if (level < LEVELS.length - 1) setLevel(level + 1); else if (!gaveUp && view.onSlow) { gaveUp = true; view.onSlow(); } } }
          else slow = 0;
        }
        lastT = now;
        paint();
        clearTimeout(settleTimer);                      // when it stops, redraw at full quality
        if (level) settleTimer = setTimeout(() => { setLevel(0); paint(); }, 220);
      },
      resize,
      dispose() { renderer.dispose(); canvas.remove(); },
    };
    // Compile the shaders in the background (where the browser can) before swapping the live ring in, so it doesn't stall.
    const bg = renderer.compileAsync && renderer.extensions.has("KHR_parallel_shader_compile");
    return (bg ? renderer.compileAsync(scene, camera) : Promise.resolve()).then(() => {
      if ("ResizeObserver" in window) new ResizeObserver(resize).observe(pin);
      pin.insertBefore(canvas, pin.firstChild);
      resize();
      return view;
    });
  });
}

window.FX = window.FX || {};
window.FX.ring3d = start;
window.FX.ring3dCapable = capable;
