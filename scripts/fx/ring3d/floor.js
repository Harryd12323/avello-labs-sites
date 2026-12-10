/* floor.js -- the floor's faint mirror image of the ring.

   Before each frame the ring is drawn once more, small, as a camera mirrored in the floor sees it (with its depth). That
   picture is laid on the floor: strongest where the ring touches it, fading and blurring with height, the way a polished
   table shows a ring in a jewellery photo. The extra drawing is about a quarter of the frame's pixels. Same approach as our
   earlier jewellery builders; written for this ring.

     const mirror = makeFloorMirror(renderer, scene, { hide: [shadowPlane] });
     mirror.place(floorY, across, fade);   // floor height, how much floor it covers, the height the image fades over
     mirror.draw(camera);                  // in place of renderer.render(scene, camera) */
import * as THREE from "three";

export function makeFloorMirror(renderer, scene, { hide = [], strength = 0.3, fade = 0.35, scale = 0.5, maxPx = 640 } = {}) {
  const rt = new THREE.WebGLRenderTarget(4, 4, { depthTexture: new THREE.DepthTexture(4, 4), samples: 4 });      // smoothed edges: the picture is small
  rt.texture.generateMipmaps = false;
  const cam = new THREE.PerspectiveCamera();
  cam.matrixAutoUpdate = false; cam.matrixWorldAutoUpdate = false;
  const material = new THREE.ShaderMaterial({
    uniforms: {
      tMirror: { value: rt.texture }, tDepth: { value: rt.depthTexture }, toPicture: { value: new THREE.Matrix4() }, toWorld: { value: new THREE.Matrix4() },
      floorY: { value: 0 }, strength: { value: strength }, fade: { value: fade }, texel: { value: new THREE.Vector2(1, 1) },
    },
    vertexShader: /* glsl */`
      uniform mat4 toPicture; varying vec4 vAt;
      void main() { vec4 w = modelMatrix * vec4(position, 1.0); vAt = toPicture * w; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: /* glsl */`
      uniform sampler2D tMirror; uniform sampler2D tDepth; uniform mat4 toWorld; uniform float floorY; uniform float strength; uniform float fade; uniform vec2 texel;
      varying vec4 vAt;
      void main() {
        vec2 uv = vAt.xy / vAt.w;
        if (vAt.w <= 0.0 || uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) discard;
        // how high above the floor is the part mirrored here: averaged over a few neighbouring depths, because the depth
        // picture can't be smoothed and the fade would otherwise change in visible steps
        float h = 0.0;
        for (int i = 0; i < 5; i++) {
          vec2 o = i == 0 ? vec2(0.0) : texel * 1.5 * vec2(i == 1 ? 1.0 : i == 2 ? -1.0 : 0.0, i == 3 ? 1.0 : i == 4 ? -1.0 : 0.0);
          float d = texture2D(tDepth, uv + o).x;
          vec4 w = toWorld * vec4((uv + o) * 2.0 - 1.0, d * 2.0 - 1.0, 1.0);
          h += (d < 1.0 ? clamp((w.y / w.w - floorY) / fade, 0.0, 4.0) : 4.0) * 0.2;
        }
        vec2 r = texel * (1.0 + 3.5 * min(h, 1.5));                          // the higher, the softer
        vec4 c = texture2D(tMirror, uv) * 0.28
          + (texture2D(tMirror, uv + r * vec2(1.0, 0.6)) + texture2D(tMirror, uv + r * vec2(-0.6, 1.0)) + texture2D(tMirror, uv + r * vec2(-1.0, -0.6)) + texture2D(tMirror, uv + r * vec2(0.6, -1.0))) * 0.12
          + (texture2D(tMirror, uv + r * vec2(2.0, -0.4)) + texture2D(tMirror, uv + r * vec2(0.4, 2.0)) + texture2D(tMirror, uv + r * vec2(-2.0, 0.4)) + texture2D(tMirror, uv + r * vec2(-0.4, -2.0))) * 0.06;
        if (c.a < 0.004) discard;
        gl_FragColor = vec4(c.rgb / c.a, c.a * strength * exp(-1.9 * h));
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false, toneMapped: false, side: THREE.DoubleSide,
  });
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), material);
  plane.visible = false; plane.renderOrder = -1; plane.frustumCulled = false;
  scene.add(plane);

  const flipY = new THREE.Matrix4(), flipX = new THREE.Matrix4().makeScale(-1, 1, 1);
  const bias = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);
  const size = new THREE.Vector2();
  const mirror = {
    light: false,          // a smaller mirror picture, for a device that is struggling while the ring turns
    place(y, across, fadeBy = fade) { plane.position.set(0, y + 0.002, 0); plane.scale.set(across, 1, across); plane.updateMatrixWorld(); material.uniforms.floorY.value = y; material.uniforms.fade.value = fadeBy; },
    draw(camera) {
      const floorY = material.uniforms.floorY.value;
      camera.updateMatrixWorld();
      renderer.getDrawingBufferSize(size);
      const k = Math.min(scale * (mirror.light ? 0.6 : 1), maxPx / Math.max(size.x, size.y)), w = Math.max(2, Math.round(size.x * k)), h = Math.max(2, Math.round(size.y * k));
      if (rt.width !== w || rt.height !== h) { rt.setSize(w, h); material.uniforms.texel.value.set(1 / w, 1 / h); }
      flipY.makeScale(1, -1, 1).setPosition(0, 2 * floorY, 0);          // the camera's mirror image in the floor, turned back to an ordinary camera
      cam.matrixWorld.copy(flipY).multiply(camera.matrixWorld).multiply(flipX);
      cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
      cam.projectionMatrix.copy(camera.projectionMatrix); cam.projectionMatrixInverse.copy(camera.projectionMatrixInverse);
      material.uniforms.toPicture.value.copy(bias).multiply(cam.projectionMatrix).multiply(cam.matrixWorldInverse);
      material.uniforms.toWorld.value.copy(cam.matrixWorld).multiply(cam.projectionMatrixInverse);
      const alpha = renderer.getClearAlpha(), was = hide.map((o) => o.visible);
      renderer.setClearAlpha(0); hide.forEach((o) => { o.visible = false; });
      try { renderer.setRenderTarget(rt); renderer.clear(); renderer.render(scene, cam); }
      finally { renderer.setRenderTarget(null); renderer.setClearAlpha(alpha); hide.forEach((o, i) => { o.visible = was[i]; }); }
      plane.visible = true;
      try { renderer.render(scene, camera); } finally { plane.visible = false; }
    },
  };
  return mirror;
}
